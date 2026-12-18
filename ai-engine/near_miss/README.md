# Near-miss analytics
Authoritative runtime implementation lives in `backend/app/services/near_miss.py`
(used by `/api/v1/near-misses/*`). `ai-engine/trajectory/` mirrors the math for
offline analysis of recorded trajectories. Both refuse to emit TTC/PET when the
required relative-motion inputs are missing — no silent interpolation.
