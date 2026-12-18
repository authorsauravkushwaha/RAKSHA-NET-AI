# Safety & Ethics Analysis — RAKSHA-NET AI

## Hazard analysis (top risks and controls)
| # | Hazard | Severity | Likelihood | Control |
|---|---|---|---|---|
| H1 | False "critical" alert desensitises operators | High | Medium | Thresholds configurable; factor-labelled reasons; operator verification before dispatch |
| H2 | Missed crash (false negative) delays ambulance | High | Low–Med | Dual-signal requirement raises recall trade-off deliberately; SOS button independent of sensors |
| H3 | Bad routing recommendation picked | Medium | Low | Routing labelled `provider` + live/fallback; dispatcher confirms before accepting; no auto-dispatch |
| H4 | Privacy harm from driver telemetry | Medium | Low (opt-in) | Consent, anonymity mode, 72 h raw retention, erasure/export endpoints |
| H5 | Over-reliance (automation bias) | Medium | Medium | UI shows confidence + provenance; verify buttons require explicit click; audit trail |
| H6 | Signage misuse / impersonation | Medium | Low | Hardware docs forbid official-style signage; legal note on highways |

## Ethical review
- **Equity:** rural corridors often least equipped; deployment should prioritise by exposure, not ability to pay.
- **Accountability:** every privileged action is audit-logged; "the AI decided" is not an acceptable answer.
- **Transparency:** operators can see factor breakdowns; documentation states what the model can and cannot know.
- **Autonomy:** no automated actuation of brakes, signals, or barriers in v1.

## Human factors
- Verification console uses colour + text (not colour alone) for state.
- Audible/visual escalation for CRITICAL requires operator acknowledgement.
- Driver alerts use plain language with bilingual roadmap (en/bn/hi included in profile).

## Residual risks (accepted, documented)
- Uncalibrated field speed estimates are labelled `estimated` but may still be misread.
- Synthetic demo metrics can be quoted out of context — hence watermarking (`measurement_note`) everywhere.
