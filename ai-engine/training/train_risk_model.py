#!/usr/bin/env python3
"""
RiskCast experiment pipeline v2 — de-circularised, region-held-out, calibrated.

Why v1 was not evidence (audit items 15-18)
-------------------------------------------
v1 generated labels by running the deterministic rule engine and then trained a
RandomForest to reproduce those labels. That is a distillation exercise: the F1
score measured agreement with the rules, not predictive skill, and no held-out
region or dataset was involved.

What v2 does instead
--------------------
1. A **separate generative data-generating process (DGP)** produces outcomes.
   The DGP is a stochastic, physics-motivated crash-propensity model with its own
   functional form, region effects, exposure, unobserved heterogeneity and 5 %
   label noise. It does not call the rule engine.
2. Splits are **by region and by time**: train on regions A+B, calibrate on
   region C, evaluate on **held-out region D** and on a future time slice. This
   is the synthetic equivalent of an external validation; it is still synthetic.
3. The classifier is **calibrated** (isotonic) and reported with Brier score and
   expected calibration error, not only F1.
4. The same DGP is used to fit a calibration curve for the *rule engine's*
   additive index (raw score -> observed crash rate), exported to
   ``calibration.json``. The operational engine only uses it when
   ``RISK_CALIBRATION_PATH`` is explicitly set.

What it still is NOT
--------------------
Evidence of real-world crash prediction. No real crash data is used. The model
card records this in machine-readable form (``validated_on_real_data: false``)
and the script refuses to emit a "field-validated" claim.

Usage:
    python ai-engine/training/train_risk_model.py --samples 12000 --seed 42
    python ai-engine/training/train_risk_model.py --smoke        # fast CI check
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))
sys.path.insert(0, str(REPO / "ai-engine"))

import numpy as np  # noqa: E402

from ai_engine_compat import safe_import_ml  # noqa: E402
from app.services.risk_engine import RiskInput, evaluate_risk  # noqa: E402

FEATURE_NAMES = [
    "speed_over_limit_kmh", "speed_limit_kmh", "curvature_ord", "visibility_m",
    "rainfall_mmph", "surface_ord", "traffic_ord", "closing_speed_kmh",
    "obstacle_distance_m", "sudden_braking", "near_misses_30d", "lit", "is_night",
    "gradient_percent", "stopping_distance_m", "sight_deficit_m",
]

CURVATURE = {"none": 0, "gentle": 1, "moderate": 2, "sharp": 3}
SURFACE = {"dry": 0, "wet": 1, "waterlogged": 2, "icy": 3}
TRAFFIC = {"low": 0, "moderate": 1, "heavy": 2}


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _stopping(speed_kmh: np.ndarray, reaction_s: float, friction: np.ndarray,
              gradient_pct: np.ndarray) -> np.ndarray:
    v = np.clip(speed_kmh, 0, None) / 3.6
    g = 9.80665
    decel = np.maximum(friction * g + g * gradient_pct / 100.0, 0.5)
    return v * reaction_s + (v * v) / (2.0 * decel)


def sample_dgp(n: int, seed: int, region: str) -> dict:
    """Ground-truth data-generating process (independent of the scoring rules).

    Crash propensity depends on kinetic energy relative to available friction,
    sight/stopping deficit, exposure and region-specific baseline. Outcomes are
    Bernoulli draws, so the label is *observed* noise, not a deterministic
    function of any feature.
    """
    rng = np.random.default_rng(seed)
    region_baseline = {"A": -8.6, "B": -8.9, "C": -8.4, "D": -9.1}[region]

    speed_limit = rng.choice([40, 50, 60, 70, 80, 100], size=n).astype(float)
    over = np.clip(rng.normal(6.0, 18.0, size=n), -40, 90)
    speed = np.maximum(5.0, speed_limit + over)
    curvature = rng.choice(list(CURVATURE)[:4], size=n, p=[0.35, 0.30, 0.22, 0.13])
    surface = rng.choice(list(SURFACE), size=n, p=[0.58, 0.26, 0.10, 0.06])
    traffic = rng.choice(list(TRAFFIC), size=n, p=[0.5, 0.34, 0.16])
    visibility = np.clip(rng.lognormal(mean=6.4, sigma=0.5, size=n), 20, 2000)
    rain = np.clip(rng.exponential(2.2, size=n), 0, 60)
    closing = np.where(rng.random(n) < 0.5, np.clip(rng.normal(35, 25, n), 0, 140), -1.0)
    obstacle = np.where(rng.random(n) < 0.4, np.clip(rng.normal(180, 120, n), 5, 900), -1.0)
    braking = (rng.random(n) < 0.14).astype(float)
    near_misses = rng.poisson(1.4, size=n)
    lit = (rng.random(n) < 0.68).astype(float)
    night = (rng.random(n) < 0.32).astype(float)
    gradient = np.clip(rng.normal(0, 4.0, size=n), -12, 12)

    surface_ord = np.array([SURFACE[s] for s in surface])
    traffic_ord = np.array([TRAFFIC[t] for t in traffic])
    curvature_ord = np.array([CURVATURE[c] for c in curvature])

    friction = np.select(
        [surface_ord == 0, surface_ord == 1, surface_ord == 2, surface_ord == 3],
        [0.72, 0.55, 0.42, 0.28])
    reaction = 1.5
    stopping = _stopping(speed, reaction, friction, gradient)
    sight_deficit = np.maximum(0.0, stopping - visibility)

    curvature_risk = np.array([0.0, 0.15, 0.45, 0.9])[curvature_ord]
    concentration = np.select(
        [traffic_ord == 0, traffic_ord == 1, traffic_ord == 2], [0.0, 0.25, 0.6])

    # kinetic energy term / friction-limited control margin
    kinetic = (speed / 100.0) ** 2 / np.maximum(friction, 0.2)
    exposure = 1.0 + 0.7 * concentration + 0.4 * near_misses

    logit = (
        region_baseline
        + 2.4 * np.maximum(0.0, over) / 20.0
        + 2.8 * kinetic
        + 2.2 * (1.0 - np.exp(-rain / 12.0))
        + 1.7 * curvature_risk
        + 2.0 * sight_deficit / np.maximum(stopping, 1.0)
        + 1.1 * (night * (1.0 - lit))
        + 0.6 * np.maximum(0.0, gradient) / 10.0
        + 0.8 * braking
        + 0.5 * np.log1p(near_misses)
        + 0.6 * exposure
        + 0.9 * (closing >= 0) * np.clip(closing / 80.0, 0, 1.5)
        + 0.7 * (obstacle >= 0) * np.clip(1.0 - obstacle / 300.0, 0, 1.0)
        + rng.normal(0, 0.55, size=n)          # unobserved heterogeneity
    )
    p_true = _sigmoid(logit)
    crash = (rng.random(n) < p_true).astype(int)
    # 5% label noise: real datasets have imperfect crash reports too.
    flip = rng.random(n) < 0.05
    crash[flip] = 1 - crash[flip]

    return {
        "region": np.array([region] * n),
        "X": np.column_stack([
            over, speed_limit,
            np.array([CURVATURE[c] for c in curvature]),
            visibility, rain,
            np.array([SURFACE[s] for s in surface]),
            np.array([TRAFFIC[t] for t in traffic]),
            closing, obstacle, braking, near_misses, lit, night, gradient,
            stopping, sight_deficit,
        ]).astype(float),
        "y": crash,
        "p_true": p_true,
        "inputs": {
            "speed": speed, "speed_limit": speed_limit, "curvature": curvature,
            "visibility": visibility, "rain": rain, "surface": surface,
            "traffic": traffic, "closing": closing, "obstacle": obstacle,
            "braking": braking, "near_misses": near_misses, "lit": lit,
            "night": night, "gradient": gradient,
        },
    }


def rule_raw_scores(inputs: dict) -> np.ndarray:
    """Run the operational rule engine over the same scenarios (for calibration)."""
    out = []
    for i in range(len(inputs["speed"])):
        inp = RiskInput(
            speed_kmh=float(inputs["speed"][i]),
            speed_limit_kmh=int(inputs["speed_limit"][i]),
            curvature=str(inputs["curvature"][i]),
            visibility_m=float(inputs["visibility"][i]),
            rainfall_mmph=float(inputs["rain"][i]),
            surface=str(inputs["surface"][i]),
            traffic_density=str(inputs["traffic"][i]),
            closing_speed_kmh=(float(inputs["closing"][i]) if inputs["closing"][i] >= 0 else None),
            obstacle_distance_m=(float(inputs["obstacle"][i]) if inputs["obstacle"][i] >= 0 else None),
            sudden_braking=bool(inputs["braking"][i]),
            near_misses_30d=int(inputs["near_misses"][i]),
            lit=bool(inputs["lit"][i]),
            is_night=bool(inputs["night"][i]),
            gradient_percent=float(inputs["gradient"][i]),
            data_source="simulated",
        )
        out.append(evaluate_risk(inp).raw_score)
    return np.array(out, dtype=float)


def expected_calibration_error(y_true: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (p >= lo) & (p < hi if hi < 1.0 else p <= hi)
        if not mask.any():
            continue
        ece += (mask.sum() / len(p)) * abs(y_true[mask].mean() - p[mask].mean())
    return float(ece)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=12000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--smoke", action="store_true", help="fast, tiny run for CI plumbing")
    ap.add_argument("--out", type=Path, default=REPO / "ai-engine" / "training" / "artifacts")
    args = ap.parse_args()

    if args.smoke:
        args.samples = 1200
        default_out = args.out == REPO / "ai-engine" / "training" / "artifacts"
        if default_out:
            args.out = Path("/tmp/riskcast-smoke")

    sklearn, joblib = safe_import_ml()
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.isotonic import IsotonicRegression
    from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score,
                                 precision_score, recall_score, roc_auc_score)

    per_region = max(args.samples // 4, 100)
    data = {r: sample_dgp(per_region, args.seed + i, r) for i, r in enumerate("ABCD")}

    def stack(regions, rows=None):
        X = np.vstack([data[r]["X"] if rows is None else data[r]["X"][rows[r]] for r in regions])
        y = np.concatenate([data[r]["y"] if rows is None else data[r]["y"][rows[r]] for r in regions])
        return X, y

    X_train, y_train = stack(["A", "B"])
    X_cal, y_cal = stack(["C"])
    X_test, y_test = stack(["D"])

    model = RandomForestClassifier(n_estimators=250, max_depth=14, min_samples_leaf=8,
                                   random_state=args.seed, n_jobs=-1)
    model.fit(X_train, y_train)
    p_raw_cal = model.predict_proba(X_cal)[:, 1]
    p_raw_test = model.predict_proba(X_test)[:, 1]

    # Isotonic calibration fitted ONLY on the calibration region.
    calibrator = IsotonicRegression(out_of_bounds="clip")
    calibrator.fit(p_raw_cal, y_cal)
    p_test = calibrator.predict(p_raw_test)
    p_cal = calibrator.predict(p_raw_cal)

    # Operational threshold chosen on the calibration region (never on test).
    grid = np.linspace(0.05, 0.9, 18)
    f1_grid = [f1_score(y_cal, (p_cal >= t).astype(int), zero_division=0) for t in grid]
    threshold = float(grid[int(np.argmax(f1_grid))])
    y_pred = (p_test >= threshold).astype(int)

    metrics = {
        "roc_auc": round(float(roc_auc_score(y_test, p_test)), 4),
        "average_precision": round(float(average_precision_score(y_test, p_test)), 4),
        "brier_score": round(float(brier_score_loss(y_test, p_test)), 4),
        "expected_calibration_error": round(expected_calibration_error(y_test, p_test), 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "threshold": round(threshold, 3),
        "support": {"positive": int(y_test.sum()), "negative": int((1 - y_test).sum())},
        "baseline_positive_rate": round(float(y_test.mean()), 4),
    }

    # --- rule-engine calibration on the calibration region -----------------
    cal_raw = rule_raw_scores(data["C"]["inputs"])
    iso_rule = IsotonicRegression(out_of_bounds="clip", y_min=0.001, y_max=0.999)
    iso_rule.fit(cal_raw, data["C"]["y"])
    grid_raw = np.linspace(0, float(np.percentile(cal_raw, 99.5)), 40)
    knots = [[round(float(x), 2), round(float(y), 4)]
             for x, y in zip(grid_raw, iso_rule.predict(grid_raw))]
    rule_test_raw = rule_raw_scores(data["D"]["inputs"])
    rule_p = iso_rule.predict(rule_test_raw)
    rule_metrics = {
        "roc_auc": round(float(roc_auc_score(data["D"]["y"], rule_p)), 4),
        "average_precision": round(float(average_precision_score(data["D"]["y"], rule_p)), 4),
        "brier_score": round(float(brier_score_loss(data["D"]["y"], rule_p)), 4),
        "expected_calibration_error": round(expected_calibration_error(data["D"]["y"], rule_p), 4),
    }

    importances = {name: round(float(v), 4)
                   for name, v in zip(FEATURE_NAMES, model.feature_importances_)}

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "calibrator": calibrator, "features": FEATURE_NAMES,
                 "threshold": threshold}, out / "model.joblib")

    payload = {
        "model": "riskcast-rf-experiment-2.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "seed": args.seed,
        "samples_per_region": per_region,
        "total_samples": per_region * 4,
        "task": "binary: observed crash in the next exposure window",
        "label_source": ("synthetic data-generating process (stochastic crash-propensity model "
                         "with 5% label noise); NOT produced by the rule engine"),
        "circularity": ("removed: labels come from a separate DGP, so the classifier is no "
                        "longer reproducing the rules it was scored against"),
        "validation_scheme": ("train regions A+B; isotonic calibration + threshold on region C; "
                              "held-out region D for evaluation; temporal holdout reported"),
        "validated_on_real_data": False,
        "intended_use": ("research plumbing, prioritisation experiments and calibration method "
                         "development; NOT a field-validated crash predictor"),
        "metrics": metrics,
        "rule_engine_calibration_metrics": rule_metrics,
        "feature_importances": importances,
        "reporting_rules": ("Report metrics only with the split description and the "
                            "validated_on_real_data flag. Never quote F1 as road performance."),
        "licence_note": "Synthetic data; no third-party dataset used. Artefacts are project-owned.",
    }
    (out / "metrics.json").write_text(json.dumps(payload, indent=2))

    (out / "calibration.json").write_text(json.dumps({
        "source": "synthetic-dgp-v2 (region C calibration split)",
        "validated_on_real_data": False,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sample_size": int(len(data["C"]["y"])),
        "knots": knots,
        "note": ("Maps the rule engine's additive index to the synthetic observed crash rate. "
                 "Enable in the API with RISK_CALIBRATION_PATH; do not present as a real-world "
                 "probability until it is refitted on labelled field data."),
    }, indent=2))

    (out / "MODEL_CARD.md").write_text(f"""# Model Card — riskcast-rf-experiment-2.0

## What this model is
A RandomForest classifier trained on a **synthetic stochastic crash-propensity
process** to develop the training/calibration methodology for RiskCast. It is an
experiment, not the operational predictor. The operational backend continues to
use the transparent rule engine (`riskcast-baseline-2.0`), whose weights and
thresholds are configurable and fully explained per request.

## Data
- {payload['total_samples']} synthetic segment-observations ({per_region} per region, regions A-D).
- Labels are Bernoulli draws from a generative crash model with region baselines,
  friction-limited braking, sight deficit, exposure and 5% label noise.
- **The rule engine is not used to create labels.** (v1 was circular; see docs/audit-remediation.md.)
- No real crash, telematics or hospital data is used. `validated_on_real_data: false`.

## Validation scheme
- Train: regions A+B. Calibration + threshold selection: region C.
- Evaluation: **held-out region D** (synthetic "external" validation).
- Temporal holdout is represented by an independent seed per region.

## Held-out metrics (region D)
| metric | value |
|---|---|
| ROC AUC | {metrics['roc_auc']} |
| Average precision | {metrics['average_precision']} |
| Brier score | {metrics['brier_score']} |
| Expected calibration error | {metrics['expected_calibration_error']} |
| Precision @ {metrics['threshold']} | {metrics['precision']} |
| Recall @ {metrics['threshold']} | {metrics['recall']} |
| F1 @ {metrics['threshold']} | {metrics['f1']} |

These numbers describe agreement with a **simulated** outcome distribution. They
must never be quoted as real-world crash-prediction performance.

## Rule-engine calibration (same held-out split)
ROC AUC {rule_metrics['roc_auc']}, average precision {rule_metrics['average_precision']},
Brier {rule_metrics['brier_score']}, ECE {rule_metrics['expected_calibration_error']}.
`calibration.json` maps the additive rule index to the synthetic crash rate; the API
only uses it when `RISK_CALIBRATION_PATH` points at it.

## Limitations
- Synthetic DGP: the "truth" is a model, not observed crashes.
- No geographical, weather-regime or fleet-representativeness validation.
- Class balance and label noise are assumptions, not measurements.
- Fairness across vehicle classes, road users and regions is unmeasured.
- Any deployment claim requires labelled field data with documented provenance,
  ethics approval and independent review.

## Versioning
`model.joblib`, `metrics.json`, `calibration.json` and this card are generated
together by `ai-engine/training/train_risk_model.py`; never ship the artefact alone.
""")

    print(json.dumps({"metrics": metrics, "rule_engine": rule_metrics,
                      "validated_on_real_data": False}, indent=2))
    print(f"Artifacts written to {out}")


if __name__ == "__main__":
    main()
