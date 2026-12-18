# RAKSHA-NET AI — ai-engine

Independent AI/ML modules. Runtime risk scoring lives in the backend
(`backend/app/services/risk_engine.py` — deterministic, explainable, configurable).
This package holds the computer-vision adapter, trajectory analytics, the
reproducible training pipeline and evaluation metrics.

## Map
| Path | Purpose | Status |
|---|---|---|
| `risk/` | Thin re-export of the backend baseline for offline analysis | implemented |
| `computer_vision/detector.py` | OpenCV MOG2 detector + calibration-gated speed | implemented; **untested on field footage** |
| `tracking/` | Centroid tracker | implemented, unit-tested via backend suite |
| `trajectory/` | TTC/PET math (parity with backend) | implemented |
| `near_miss/` | Docs pointer | n/a |
| `crash_detection/` | Docs pointer (state machine is backend-side) | n/a |
| `training/train_risk_model.py` | Reproducible synthetic-data distillation pipeline | implemented; metrics in artifacts/metrics.json |
| `evaluation/` | Precision/recall/F1/FPR/FNR + confusion matrix | implemented; used by training CLI |

## Honesty rules
1. No dataset without documented provenance + licence reaches this repository.
2. Synthetic data tests workflows; it proves nothing about real-world crashes.
3. Reported metrics describe fit to the label source that produced them, and are
   labelled as such. If you cannot name the label source, you cannot cite the metric.

## Running
```
pip install -r backend/requirements-ml.txt
python ai-engine/training/train_risk_model.py --samples 4000 --seed 42
```
