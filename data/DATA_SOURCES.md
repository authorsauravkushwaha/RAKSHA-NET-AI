# Data Sources & Provenance
**Policy:** RAKSHA-NET ships with *demonstration geography* (West Bengal, India) and synthetic
telemetry. Every seed/fixture is labelled `simulated`. No real crash records, patient data,
CCTV footage or personal data are bundled in this repository.

## Bundled data
| Dataset | Source | Licence | Use |
|---|---|---|---|
| Demo corridor geography | OSM-compatible coordinates, hand-picked | ODbL (OSM) | Demo maps |
| Seed hospitals/ambulances | Fictional "(DEMO)" entries, NOT real resources | Project-owned | Demo dispatch |
| Synthetic telemetry | `simulation/generators/telemetry_fuzzer.py` | Project-owned | Load/tests |
| Risk model training labels | `riskcast-baseline-1.0` rules on synthetic inputs | Project-owned | Plumbing validation only |

## Third-party datasets you may add (with full provenance)
| Dataset | Candidate | Licence notes | Caveats |
|---|---|---|---|
| US national crash data | NHTSA FARS | Public domain (US gov) | US driving context; mapping to Indian corridors is not defensible |
| Local accident black-spots | MoRTH / state PWD published lists | Government open data (check terms) | Coordinates often rounded; verify |
| OpenStreetMap | © OpenStreetMap contributors | ODbL | Attribution required; keep notices |
| Weather | IMD open data / Open-Meteo | Check terms per provider | Free IMD APIs limited; Open-Meteo attribution |
| Research crash datasets | e.g. TU Delft, Kaggle sets | Per-dataset licence, often CC-BY | Many exclude India; document choice |

## Rules before any dataset enters `data/`
1. Write down: source URL, licence, retrieval date, intended use, redistribution rights.
2. Verify persons are not identifiable (faces, plates, device IDs).
3. Keep raw files out of git if licence forbids redistribution; commit only derived, de-identified artefacts.
4. Log the decision in `data/PROVENANCE.md` (create on first real ingest).

## Measurement honesty
- Radar/CV speed from this project's reference hardware is **uncalibrated** ⇒ label `estimated`.
- Simulation outputs are **scenarios, not measurements**.
- No metric in this repo may be presented as "X% crash reduction" — such claims require
  controlled field deployment with IRB/ethics oversight; none has occurred.
