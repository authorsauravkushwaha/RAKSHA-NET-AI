# Research grounding (reading list + honesty rules)

RAKSHA-NET is an engineering artefact informed by public research areas. We do not fabricate citations.
When extending the model, add real, verifiable references here.

## Relevant bodies of work (search these a starting points)
- TTC (Time-to-collision) and PET (Post-encroachment time) as near-miss surrogates — long literature (Hayward; academic reviews on surrogate safety).
- Crash *frequency* hotspot models (GLM/Negative Binomial) with exposure offsets (AADT × segment length).
- Deterministic rule-based advisory systems vs ML black-boxes: we ship the explainable baseline deliberately.
- Foundation-model / video approaches for roadside CV remain research-grade for Indian mixed traffic.

## Honesty rules for contributors
1. No invented papers, DOIs, or "studies show 40% reduction" claims. If you cannot cite it, do not write it.
2. Distinguish **descriptive** (hotspots observed) from **predictive** (would-be crashes) from **prescriptive** (advice given).
3. Synthetic-data metrics are labelled as fitting the generator, never as "real-world accuracy".
4. Safety-critical wording: this platform is *decision support*; final responsibility is with the human operator.
