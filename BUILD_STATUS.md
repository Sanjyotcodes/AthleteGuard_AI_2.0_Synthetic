# AthleteGuard AI 2.0 — build status

Synthetic-season prototype: 500 fictional players, 21 teams, 2025-07-01 to 2026-06-30. Research prototype; no clinical validation. Full description in [SUMMARY.md](SUMMARY.md).

## Completed work

- **Reference audit and generator design.** Aggregate profiles of SoccerMon (CC BY 4.0; one team-season used for fitting) and Caribou/Transfermarkt Danish Superliga 2020–2023 (CC0-1.0); `reports/phase1_reference.md`, `reports/generator_design.md`, `data/synthetic/source_manifest.json`. salimt injury histories blocked (no licence; not downloaded).
- **Generator** (`synth/fit.py`, `synth/generate.py`): deterministic day-by-day simulator; aggregate parameters only. Key fidelity targets: readiness lag-1/lag-7 autocorrelation, reporting Markov P(r|r) 0.884 / P(r|miss) 0.315, load→next-day readiness r −0.25.
- **Dataset** `data/synthetic/season_2025_26` (seed 20261206): 182,500 player-days; 143,282 wellness reports; 158,492 sessions; 615 team fixtures; 784 injury and 427 illness episodes (assumption-driven). Quality: integrity 49/49; realism 70/75 within tolerance (`reports/data_quality_season_2025_26.md`).
- **Pipeline for any dataset folder:** `synth.ingest` (club CSV contract, `docs/DATA_CONTRACT.md`) or `synth.generate` → `synth.features` → `synth.train_bundle` (models locked and hashed before held-out evaluation).
- **Models (synthetic-only results):** readiness logistic regression `ag-rea-b6ab6d492c96`, AUROC temporal 0.669 / external 0.659, conformal coverage 0.897 / 0.894; injury logistic regression `ag-inj-15b8361e7b4b`, AUROC 0.620 / 0.643, unstable across simulated seasons (null 0.526 / 0.486, strong 0.746 / 0.760, seeds 11 and 23 0.458–0.574). The injury score is unreliable in the demonstration data and the UI says so.
- **Website:** FastAPI (`backend/main.py`, `backend/dataset_service.py`) + React; eight modules (squad overview, athletes, tactics board, check-in & what-if, review queue, season replay, model lab, dataset & methods), plain-language caption under every number.

## Executed verification (2026-12-11, Windows 11, Python 3.11.9)

- `pytest -q`: 41 passed.
- `npm run build`: pass. `npm run test:unit`: 13/13.
- Playwright `e2e/demo.spec.ts`: 8/8 including a 390 px phone viewport (last run 2026-12-06; not re-run after the repository cleanup).

## 2026-12-11 — repository made synthetic-only

Removed the earlier real-data prototype's app code, results, demo material and documents from this repository (it lives in its own repository). The shared `ml/` modelling library is kept; `backend/main.py` now serves dataset folders only. Git history was restarted from a single commit. The default dataset is committed so a fresh clone runs without regeneration.

## Known gaps

- No real athlete has been scored; club data must be retrained and validated.
- Injury and illness rates, risk multipliers and durations are placeholder assumptions.
- Match exposure patterns come from men's Danish football (domain shift).
- 3D tactics view and an accessibility scan were not re-run against the current frontend.
- Larger generator profiles (1,000 × 730, 5,000 × 365) not run.
