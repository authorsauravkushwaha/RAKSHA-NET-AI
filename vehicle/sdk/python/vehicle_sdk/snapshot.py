"""Read-only Linux gateway interface for an OEM-published atomic signal snapshot."""
from __future__ import annotations

import json
import math
import os
import stat
from datetime import datetime, timezone
from pathlib import Path

from .signal_source import SignalSource, SignalUnavailable, VehicleState

_MAX_BYTES = 1024


class SnapshotSource(SignalSource):
    def __init__(self, path: Path):
        if not path.is_absolute():
            raise ValueError("Signal snapshot path must be absolute")
        self.path = path
        self._last_seen: datetime | None = None

    def read(self) -> VehicleState:
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise ValueError("Not a regular file")
                content = stream.read(_MAX_BYTES + 1)
            if len(content) > _MAX_BYTES:
                raise ValueError("Snapshot too large")
            sample = json.loads(content)
            if not isinstance(sample, dict) or set(sample) != {"version", "observed_at", "speed_kmh"}:
                raise ValueError("Invalid snapshot fields")
            if type(sample["version"]) is not int or sample["version"] != 1:
                raise ValueError("Unsupported snapshot version")
            speed = sample["speed_kmh"]
            if type(speed) not in (int, float) or not 0 <= speed <= 350 or not math.isfinite(speed):
                raise ValueError("Invalid speed")
            timestamp = datetime.fromisoformat(sample["observed_at"])
            if timestamp.utcoffset() is None or timestamp.utcoffset().total_seconds() != 0:
                raise ValueError("Expected UTC producer timestamp")
            age = (datetime.now(timezone.utc) - timestamp).total_seconds()
            if not 0 <= age <= 5 or (self._last_seen is not None and timestamp <= self._last_seen):
                raise ValueError("Snapshot is stale, repeated or from the future")
        except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise SignalUnavailable("No fresh valid OEM speed snapshot") from exc
        self._last_seen = timestamp
        return VehicleState(speed_kmh=float(speed), observed_at=timestamp.isoformat())


def create_source() -> SignalSource:
    return SnapshotSource(Path(os.environ.get("RAKSHA_SIGNAL_SNAPSHOT", "/run/oem-signals/speed.json")))
