# Model Card — riskcast-rf-experiment-2.0

## What this model is
A RandomForest classifier trained on a **synthetic stochastic crash-propensity
process** to develop the training/calibration methodology for RiskCast. It is an
experiment, not the operational predictor. The operational backend continues to
use the transparent rule engine (`riskcast-baseline-2.0`), whose weights and
thresholds are configurable and fully explained per request.

## Data
- 8000 synthetic segment-observations (2000 per region, regions A-D).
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
| ROC AUC | 0.867 |
| Average precision | 0.7455 |
| Brier score | 0.1191 |
| Expected calibration error | 0.0462 |
| Precision @ 0.3 | 0.6496 |
| Recall @ 0.3 | 0.7591 |
| F1 @ 0.3 | 0.7001 |

These numbers describe agreement with a **simulated** outcome distribution. They
must never be quoted as real-world crash-prediction performance.

## Rule-engine calibration (same held-out split)
ROC AUC 0.7774, average precision 0.5896,
Brier 0.1579, ECE 0.038.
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
