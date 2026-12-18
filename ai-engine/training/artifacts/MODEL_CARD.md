# Model Card — riskcast-rf-experiment-1.0

- **Task**: binary risk flag (high|critical vs low|moderate)
- **Data**: 3000 synthetic samples, seed 42. Label source: riskcast-baseline-1.0 rules.
- **Held-out metrics**: precision 0.9133, recall 0.8576, F1 0.8846,
  FPR 0.069, FNR 0.1424 (see metrics.json).
- **Limitations**: learns the baseline, not the road. UNVALIDATED on real crashes. Do not deploy
  for enforcement or automated dispatch. Requires labelled instrumented-corridor data + IRB/ethics review
  and provenance-checked licences before any field evaluation claim.
- **Versioning**: artefact + metrics.json + this card are regenerated together; never ship the .joblib alone.
