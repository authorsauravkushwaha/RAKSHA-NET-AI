#!/usr/bin/env python3
"""
Reproducible training pipeline for the RiskCast *experimental* model.

WHAT THIS IS: trains a RandomForest to distil the deterministic baseline
(riskcast-baseline-1.0) on synthetic scenario data. The artefact proves the
training/evaluation plumbing works and gives a sane starting point.
WHAT THIS IS NOT: evidence of real-world crash prediction. Synthetic labels
can only reproduce the rules that generated them. A production model requires
labelled telemetry from instrumented sites with documented provenance and licence
(see data/DATA_SOURCES.md), calibrated per corridor, before any field claim.

Outputs (in --out): model.joblib, metrics.json, MODEL_CARD.md
Run: python ai-engine/training/train_risk_model.py --seed 42
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # ai-engine/

import numpy as np  # noqa: E402

from app.services.risk_engine import RiskInput, evaluate_risk  # noqa: E402
from ai_engine_compat import safe_import_ml  # noqa: E402


def generate_synthetic(n: int, seed: int):
    rng = np.random.default_rng(seed)
    X, y = [], []
    for _ in range(n):
        curvature = rng.choice(["none", "gentle", "moderate", "sharp"], p=[0.3, 0.3, 0.25, 0.15])
        surface = rng.choice(["dry", "wet", "waterlogged", "icy"], p=[0.6, 0.25, 0.1, 0.05])
        inp = RiskInput(
            speed_kmh=float(rng.uniform(30, 130)),
            speed_limit_kmh=int(rng.choice([40, 50, 70, 80])),
            curvature=str(curvature),
            visibility_m=float(rng.uniform(50, 1000)),
            rainfall_mmph=float(rng.exponential(2.0)),
            surface=str(surface),
            traffic_density=str(rng.choice(["low", "moderate", "heavy"], p=[0.5, 0.35, 0.15])),
            closing_speed_kmh=float(rng.uniform(0, 90)) if rng.random() < 0.5 else None,
            obstacle_distance_m=float(rng.uniform(10, 400)) if rng.random() < 0.4 else None,
            sudden_braking=bool(rng.random() < 0.15),
            near_misses_30d=int(rng.poisson(1.5)),
            lit=bool(rng.random() < 0.7),
            is_night=bool(rng.random() < 0.3),
            gradient_percent=float(rng.uniform(-8, 8)),
            confidence=0.7,
            data_source="simulated",
        )
        res = evaluate_risk(inp)
        X.append([
            inp.speed_kmh, inp.speed_limit_kmh,
            {"none": 0, "gentle": 1, "moderate": 2, "sharp": 3}[str(curvature)],
            inp.visibility_m, inp.rainfall_mmph,
            {"dry": 0, "wet": 1, "waterlogged": 2, "icy": 3}[str(surface)],
            {"low": 0, "moderate": 1, "heavy": 2}[inp.traffic_density],
            inp.closing_speed_kmh if inp.closing_speed_kmh is not None else -1.0,
            inp.obstacle_distance_m if inp.obstacle_distance_m is not None else -1.0,
            int(inp.sudden_braking), inp.near_misses_30d, int(inp.lit), int(inp.is_night),
            inp.gradient_percent,
        ])
        y.append(1 if res.category in ("high", "critical") else 0)
    return np.array(X, dtype=float), np.array(y, dtype=int)


FEATURE_NAMES = ["speed_kmh", "speed_limit_kmh", "curvature_ord", "visibility_m", "rainfall_mmph",
                 "surface_ord", "traffic_ord", "closing_speed_kmh", "obstacle_distance_m",
                 "sudden_braking", "near_misses_30d", "lit", "is_night", "gradient_percent"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("ai-engine/training/artifacts"))
    args = parser.parse_args()

    sklearn, joblib = safe_import_ml()
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import train_test_split

    X, y = generate_synthetic(args.samples, args.seed)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=args.seed, stratify=y)

    model = RandomForestClassifier(n_estimators=200, max_depth=12, random_state=args.seed, n_jobs=-1)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # ai-engine/
    from evaluation import confusion_counts, evaluate_binary

    tp, fp, tn, fn = confusion_counts(y_test.tolist(), y_pred.tolist())
    metrics = evaluate_binary(y_test.tolist(), y_pred.tolist())
    metrics_d = metrics.as_dict()
    metrics_d["confusion_matrix"] = {"tp": tp, "fp": fp, "tn": tn, "fn": fn}
    metrics_d["feature_names"] = FEATURE_NAMES
    metrics_d["feature_importances"] = {name: round(float(imp), 4) for name, imp in zip(FEATURE_NAMES, model.feature_importances_)}

    args.out.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, args.out / "model.joblib")
    payload = {
        "model": "riskcast-rf-experiment-1.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "seed": args.seed,
        "samples": int(args.samples),
        "task": "binary: high-or-critical vs rest",
        "label_source": "riskcast-baseline-1.0 (deterministic rules) on SYNTHETIC scenarios",
        "intended_use": "plumbing validation and prioritisation; NOT a validated crash predictor",
        "metrics": metrics_d,
        "licence_note": "Synthetic data; no third-party dataset used. Model artefact is project-owned.",
    }
    (args.out / "metrics.json").write_text(json.dumps(payload, indent=2))
    (args.out / "MODEL_CARD.md").write_text(f"""# Model Card — riskcast-rf-experiment-1.0

- **Task**: binary risk flag (high|critical vs low|moderate)
- **Data**: {args.samples} synthetic samples, seed {args.seed}. Label source: riskcast-baseline-1.0 rules.
- **Held-out metrics**: precision {metrics_d['precision']}, recall {metrics_d['recall']}, F1 {metrics_d['f1']},
  FPR {metrics_d['false_positive_rate']}, FNR {metrics_d['false_negative_rate']} (see metrics.json).
- **Limitations**: learns the baseline, not the road. UNVALIDATED on real crashes. Do not deploy
  for enforcement or automated dispatch. Requires labelled instrumented-corridor data + IRB/ethics review
  and provenance-checked licences before any field evaluation claim.
- **Versioning**: artefact + metrics.json + this card are regenerated together; never ship the .joblib alone.
""")
    print(json.dumps(payload["metrics"], indent=2))
    print(f"Artifacts written to {args.out}")


if __name__ == "__main__":
    main()
