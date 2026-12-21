"""Synthetic Linux reference-gateway fault tests. No vehicle or bus access."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vehicle_sdk import VehicleAgent, VehicleConfig  # noqa: E402
from vehicle_sdk.signal_source import SignalUnavailable  # noqa: E402
from vehicle_sdk.snapshot import SnapshotSource  # noqa: E402


def write(path, *, age=0.1, **overrides):
    payload = {"version": 1, "observed_at": (datetime.now(timezone.utc) - timedelta(seconds=age)).isoformat(),
               "speed_kmh": 42, **overrides}
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload))
    temp.replace(path)


@pytest.mark.parametrize("fault", ["missing", "partial", "stale", "future", "symlink", "fifo", "oversized", "nan", "identity", "version"])
def test_snapshot_rejects_invalid_observations(tmp_path, fault):
    path = tmp_path / "speed.json"
    if fault == "partial":
        path.write_text('{"version":')
    elif fault == "stale":
        write(path, age=10)
    elif fault == "future":
        write(path, age=-10)
    elif fault == "symlink":
        path.symlink_to(tmp_path / "other")
    elif fault == "fifo":
        os.mkfifo(path)
    elif fault == "oversized":
        path.write_text(" " * 1025)
    elif fault == "nan":
        write(path, speed_kmh=float("nan"))
    elif fault == "identity":
        write(path, vin="fixture")
    elif fault == "version":
        write(path, version=True)
    with pytest.raises(SignalUnavailable):
        SnapshotSource(path).read()


def test_agent_skips_duplicates_and_recovers_after_provider_restart(tmp_path):
    class Sink:
        def __init__(self):
            self.events = []

        def send(self, payload):
            self.events.append(payload)
            return 201, None

    path = tmp_path / "speed.json"
    sink = Sink()
    config = VehicleConfig(signal_source="obd_can", backend_url="https://example.test/api/v1",
                           device_secret="fixture-credential")
    agent = VehicleAgent(config, SnapshotSource(path), sink)
    assert agent.run_once() is None
    assert agent.health()["status"] == "degraded"
    write(path, age=1)
    assert agent.run_once()["speed_kmh"] == 42
    assert agent.run_once() is None
    path.unlink()
    assert agent.run_once() is None
    write(path, speed_kmh=20)
    assert agent.run_once()["speed_kmh"] == 20
    assert agent.health()["status"] == "online"
    assert agent.unavailable_samples == 3
    assert [event["raw_source"] for event in sink.events] == ["estimated", "estimated"]
    assert all(event["lat"] is None and event["lng"] is None for event in sink.events)


def test_abrupt_agent_process_loss_exposes_volatile_queue(tmp_path):
    """SIGKILL models process loss only, not physical power or storage behavior."""
    import subprocess

    path = tmp_path / "speed.json"
    write(path)
    script = '''
import sys
import time
from pathlib import Path
from vehicle_sdk import VehicleAgent, VehicleConfig
from vehicle_sdk.snapshot import SnapshotSource

class Offline:
    def send(self, payload):
        return 0, None

agent = VehicleAgent(VehicleConfig(signal_source="obd_can"), SnapshotSource(Path(sys.argv[1])), Offline())
if sys.argv[2] == "first":
    agent.run_once()
    print(len(agent.queue), flush=True)
    time.sleep(30)
else:
    print(len(agent.queue), flush=True)
'''
    command = [sys.executable, "-c", script, str(path)]
    cwd = Path(__file__).resolve().parents[1]
    with subprocess.Popen([*command, "first"], cwd=cwd, stdout=subprocess.PIPE, text=True) as process:
        try:
            import select

            ready, _, _ = select.select([process.stdout], [], [], 5)
            assert ready and process.stdout.readline().strip() == "1"
        finally:
            process.kill()
            process.wait(timeout=5)
    output = subprocess.check_output([*command, "restart"], cwd=cwd, text=True, timeout=5)
    assert output.strip() == "0"
