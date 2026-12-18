# Contributing
Thanks for helping make roads safer. This codebase touches life-safety decisions — quality bars are high.

## Ground rules
1. **Honesty first.** Every data path carries provenance (`raw_source`). Never label estimated/derived data as measured.
2. **Human-in-the-loop.** No automated emergency dialing, enforcement or actuation will be merged.
3. **Explainability.** Risk outputs must expose factor contributions. No black-box scores without a breakdown.
4. **Tests.** Backend: `pytest`. Frontend: `vitest`. New logic needs a test that fails before the fix.
5. **Provenance.** New datasets require licence + source documentation in `data/DATA_SOURCES.md`.

## Dev loop
```bash
./scripts/setup.sh && ./scripts/run-demo.sh
cd backend && pytest -q
cd frontend && npm test && npm run build
```

## PR checklist
- [ ] No secrets committed; `.env` untouched
- [ ] Provenance labels correct (`real|simulated|uploaded|estimated`)
- [ ] Audit-log path updated if a privileged action was added
- [ ] Docs updated (README/DEVELOPMENT_STATUS/endpoint reference)
- [ ] If behavior changed: `docs/openapi-reference.md` regenerated (`curl localhost:8000/api/v1/openapi.json`)

## Style
Python: type hints, 100-col, ruff-ish. TypeScript: strict mode; functional components; Tailwind utilities;
no `any` without a comment explaining why.
