# AthleteGuard AI 2.0 — Project Summary

Last updated: 2026-12-11

This file describes the whole project: what it is, what was built, how it works, what the numbers mean, how to run it, and where its limits are. For the build log see [BUILD_STATUS.md](BUILD_STATUS.md).

---

## 1. What this project is

AthleteGuard AI is an athlete-monitoring prototype for football (soccer) sports-science staff. Each morning it uses only data recorded **before** that morning to estimate two things per player:

1. **Readiness dip (next 3 days)**: the chance that the player's self-reported readiness falls at least one standard deviation below their own 28-day average on at least one of the next three days.
2. **New injury (next 7 days)**: an experimental score for a new injury starting within a week.

Version 2.0 is built so it can be shown without real athletes and later fed real club data:

- The whole website runs on **500 fictional players in 21 fictional teams**, over **one real-calendar season: 1 July 2025 to 30 June 2026**.
- The website reads a **dataset folder in a fixed format**. The synthetic season is one such folder. A club's own CSV exports, converted with the importer, become another. Nothing in the website changes.
- Every number on screen has a one-line plain-language explanation under it.

It is a research prototype. It is **not** a diagnosis, medical clearance, playing-time recommendation or injury-prevention tool.

---

## 2. Data sources

| ID | Source | Licence | How it is used |
|---|---|---|---|
| **SM** | SoccerMon `subjective.zip` (Zenodo 10033832; Midoglu et al. 2024) | CC BY 4.0 | Learn wellness, training and reporting patterns. **Fit partition: one team-season** (23 athletes, 5,912 athlete-days); the rest is never used to fit. |
| **CA** | dcaribou/transfermarkt-datasets, snapshot 2026-09-05 (6 CSV tables, about 180 MB) | Repository CC0-1.0 | Learn fixture density, starting roles and minutes. Reference = Danish Superliga clubs 2020–2023 (48 club-seasons, 883 players); 2024 held out as a yardstick. Men's football, so every use is labelled a domain-shifted assumption. |
| **TI** | salimt/football-datasets injury histories | **None found** | **Blocked. Not downloaded.** Injury rates and durations are therefore stated assumptions. |

Why Denmark: Caribou has no appearance rows for Norway or Sweden, and the Danish league has complete lineup and appearance coverage in the five-substitute era matching SoccerMon's seasons.

Raw third-party data is kept in `data/raw/` and `data/reference/` and is git-ignored. To re-fit the generator: run `python -m ml.data_loader --download` (fetches SoccerMon `subjective.zip` into `data/raw/` and builds `data/processed/`), place the Caribou snapshot in `data/reference/caribou/`, then run `python -m synth.profile_soccermon`, `synth.profile_caribou`, `synth.fit` and `synth.manifest`. No real player identity, name or record is copied into the synthetic data (checks confirm no SoccerMon ID, no Caribou name match and no copied 28-day readiness sequence).

---

## 3. The synthetic dataset

`data/synthetic/season_2025_26/` (seed 20261206). It is committed to the repository (about 20 MB) and can be rebuilt from code.

| Item | Value |
|---|---|
| Players / teams | 500 / 21 (about 24 per squad; IDs `AG-SYN-000001…`, teams `AG-SYN-T01…`) |
| Timeline | 2025-07-01 to 2026-06-30 (365 days, 182,500 player-days) |
| Pre-season warm-up | First 28 days flagged `is_warmup`, excluded from training and testing |
| League window | August 2025 to May 2026, winter break 24 Dec to 6 Feb (this seed), June off-season |
| Wellness reports | 143,282 (about 79% of player-days) |
| Training sessions | 158,492 |
| Team fixtures | 615 |
| Injury episodes | 784 (assumption-driven) |
| Illness episodes | 427 (assumption-driven) |

Every record carries `is_synthetic=true`. Personal histories reset at the season start (July), not 1 January.

### How the generator works (`synth/generate.py`)

A day-by-day simulator, one seed, deterministic:

1. **Fit** (`synth/fit.py`): extracts aggregate parameters only, never individual records, into `data/synthetic/fitted_params.json`.
2. **Population**: fictional names, positions (from Danish league proportions), ages, heights, foot, hidden player traits.
3. **Fixtures**: round-robin league plus cup and other matches, using Danish rest-day patterns, with a winter break.
4. **Each day**: injury and illness onsets (a hazard that depends on yesterday's state), match lineups and minutes, training sessions and effort, wellness answers, reporting behaviour.
5. **Wellness model**: a slow plus a fast autocorrelated component per field (to match SoccerMon's lag-1 and weekly lag-7 patterns), correlated across fields, shifted by yesterday's training load (SoccerMon: load z-score to next-day readiness r = −0.25), and discretised to the real 1–5 / 1–10 level proportions.
6. **Reporting**: a two-state Markov process (SoccerMon: P(report | reported yesterday) = 0.884, P(report | missed yesterday) = 0.315) with a two-type missed-gap mixture.
7. **Features and labels are computed afterwards** (`synth/features.py`) from the exported tables only. Hidden traits, hazards and return dates never reach the model.

### Assumptions (placeholders, not data estimates)

Defined in `data/synthetic/generator_config.json`. Injury base rate 1.0 per player-season; risk multipliers 1.3–2.0 for load spikes, fixture congestion, prior injury and recent return; durations 7 days (minor) or 35 days (major) median; illness 1.0 per season. Each is run three ways (null, default, strong) to show what the models learn from the assumptions alone.

### Data quality (`reports/data_quality_season_2025_26.md`)

- **Integrity: 49/49 checks pass.** Examples: unique player-days, keys valid, no minutes or sessions while injured, one fixture per team per day, no overlapping injuries, derived features equal an independent recomputation, no forbidden column in the model inputs.
- **Realism: 70/75 statistics within tolerance** (tolerance = the larger of twice a real-data yardstick or 0.05). Documented misses: sleep-duration day-to-day autocorrelation (0.15 vs 0.07), matches per team-season (28 vs 27), share of short-rest gaps (0.07 vs 0.18), and two starting-share figures (squads of about 24 vs about 34 listed per Danish club).
- Caveat: the realism comparison uses the same reference data the generator was fitted on, so it shows reproduction, not independent validation.

---

## 4. The models

All classical machine learning (no deep learning).

### Training protocol (`synth/train_bundle.py`)

A frozen protocol, defined per dataset in `dataset_protocol.json`:

- **Development teams: 13** (train and tune) and **external teams: 8** (testing only).
- Model selection on two purged rolling-origin folds (logistic regression is preferred if within 0.01 AUROC of XGBoost).
- Separate blocks for fitting (to 2025-10-15), probability calibration (sigmoid), conformal sets (MAPIE LAC, 90% nominal) and the Alert/Watch policy.
- SHAP explanations with a training-only background.
- Models and thresholds are **locked and hashed before** any held-out evaluation.
- Held-out cohorts: **temporal** (development teams, from 2026-01-23) and **external** (unseen teams, full season).
- Past-only features: for a morning cutoff, only records dated before that day are used. Tests change future data and confirm today's features do not move.

### Readiness (3-day dip)

- Features: 52 past-only wellness and load features (`ml/feature_engineering.py`).
- Champion: logistic regression. Alert at 0.65, Watch at 0.325.
- Results (synthetic data only):

| Cohort | AUROC (95% range) | Brier | Uncertainty-set coverage | Abstention |
|---|---|---|---|---|
| Temporal | 0.669 (0.660–0.677) | 0.226 | 0.897 | 27% |
| External | 0.659 (0.647–0.668) | 0.228 | 0.894 | 27% |

- The strict Alert policy did not meet its development sensitivity and burden target. This is reported, not hidden.
- Quality gate: a player is scored only with 14 reports in the last 28 days, at least 5 in the last 7, the latest within 2 days, and non-zero variation.
- The vectorised scorer (`synth/scoring.py`) is checked to match the reference predictor (`ml/predict.py`) exactly.

### Injury (7-day new injury) — experimental

- Logistic regression on match exposure, injury history, recent wellness and load summaries, with inputs capped at the training range and sigmoid calibration.
- "Elevated" starts at 4.95% (the 90th percentile of development policy-block scores, fixed in advance).
- Results (synthetic data only): AUROC 0.620 (0.577–0.659) temporal, 0.643 (0.610–0.676) external.
- **Stability across simulated seasons:**

| Simulated season | Temporal | External |
|---|---|---|
| Default assumptions (this dataset) | 0.620 | 0.643 |
| All assumed injury links switched off | 0.526 | 0.486 |
| Assumed links made stronger | 0.746 | 0.760 |
| Other random seed 11 | 0.458 | 0.491 |
| Other random seed 23 | 0.574 | 0.574 |

**Reading:** the injury score learns the simulator's assumptions. With the links off it falls to chance; on other random seasons it ranges from chance to modest. It is **not reliable** in the demonstration data, and the website says so.

### What these numbers do and do not mean

- Synthetic-only AUROC values describe the simulator, not real-world accuracy.
- An earlier one-time check (archived in `reports/archive/`) trained the same logistic pipeline on real SoccerMon data, synthetic data, or both, and scored it once on real held-out athletes. AUROC was 0.599 / 0.603 / 0.609 and 0.575 / 0.564 / 0.570 on the two holdouts, with overlapping intervals. **No benefit from synthetic data was demonstrated.** That check was not repeated on the 2025/26 dataset.

---

## 5. The website

React 19 + Vite + TypeScript + Tailwind, Recharts, three.js (3D tactics view). Hash-routed pages. All pages follow the same pattern: a team selector (the 21 fictional teams, showing only that squad), a "Morning cutoff" date, a demo-data banner, and a one-line caption under each number.

| Module | What staff see |
|---|---|
| **Squad overview** | Counts of Alert / Watch / Routine / Not-enough-data; injury-score Elevated count; unavailable players; squad readiness trend; who could be scored; tactics preview; the roster table with name, number, position, availability, readiness status, 3-day dip chance, 7-day injury score, latest readiness, reporting rate. |
| **Athletes** | Search all 500 players by name, `#number`, ID or team (opening a player switches to their team), plus the selected squad's roster. Player profile with six fact tiles, readiness history, training load, score history, injury and illness history, recent matches, self-reported complaints; an AI-analysis tab with the SHAP breakdown for readiness and an exact additive breakdown for injury. |
| **Tactics board** | 2D/3D staff planning board, populated from the roster by name and shirt number; playing roles come from sub-positions. Monitoring data is context, never a selection rule. |
| **Check-in & what-if** | (1) Enter a wellness check-in and see both scores recomputed. (2) Change sleep, training load, extra match, rest days or missed reports and see which inputs change and how both scores respond. Edits run on in-memory copies; history is never changed. |
| **Review queue** | Players listed for a readiness Alert or Watch, or an elevated injury score, with "why listed", episode start, and a staff note that persists. Notes never change a score. |
| **Season replay** | Step day by day; the next 3 days of readiness and the next 7 days of injuries stay hidden until an explicit "Reveal" click. |
| **Model lab** | Measured results on held-out data with plain-language glossary, targets vs measured, calibration and ROC curves, baselines, development comparison, the injury model and its stability table, pending research and limits. Marked as measured on simulated players. |
| **Dataset & methods** | Data counts, quality checks, sources and licences, assumptions, the "Use your own data" guide, the full data dictionary (146 fields with source tags), and the training and testing protocol. |

### Plain-language rules in the interface

- Status meanings are written out (for example "Watch: worth a check-in: raised or uncertain chance of a dip").
- "Routine" is never described as "healthy" or "safe".
- Missing values show a dash with a reason, never zero.
- Injury "Elevated" says it is a prompt for a conversation, not a prediction of injury.

---

## 6. Using real club data (the product path)

The website serves one **dataset folder in a canonical format**. Steps (full guide: [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md)):

1. **Export** seven CSV files from club systems: `players`, `wellness`, `training_sessions`, `fixtures`, `appearances`, `injuries`, optional `illnesses`, plus a short `dataset_protocol.json` (which teams and dates train, which test). Header-only templates are in `data/templates/`; a complete small example (one fictional squad, 90 days) is in `data/templates/example/`.
2. **Check and convert**: `python -m synth.ingest --source <folder> --out data/datasets/<name>`. It stops with a list of problems (missing columns, bad dates, out-of-range scores, unknown players, a team with two fixtures on a date).
3. **Build inputs and train**: `python -m synth.features --run <dataset>` then `python -m synth.train_bundle --run <dataset>`. Models are retrained on the club's data and locked before testing.
4. **Open the dashboard on it**: set `ATHLETEGUARD_DATASET=<dataset folder>` and start the app.

Rules: models trained on fictional players are never used for real athletes; treat the first season as validation; keep club data local and out of version control (`data/datasets/` is git-ignored); injury scores need real injury records before they can be trusted.

A test (`test_ingest_round_trip_reproduces_features`) exports the demo data to CSV, imports it, rebuilds features, and checks the model inputs are identical. It found and fixed two real ingest bugs.

---

## 7. Architecture

```
data/raw/subjective.zip ──┐                     (public reference data, git-ignored)
data/reference/caribou ───┼─ synth.fit ─> fitted_params.json
generator_config.json ────┘        │
                                   v
                       synth.generate  ──>  dataset folder  <── synth.ingest <── club CSVs
                                   │        (players, teams, fixtures, appearances,
                                   │         training_sessions, wellness_daily,
                                   │         injury_events, illness_events,
                                   v         dataset_protocol.json, run_manifest.json)
                       synth.features  ──>  player_day_features.parquet + labels.parquet
                                   │          (ml/ feature and label code)
                                   v
                       synth.train_bundle ─> models/*.joblib + manifests, metrics.json
                                   │
                                   v
        FastAPI (backend/main.py) ─ DatasetService ─ synth.scoring (locked models)
                  │                      └─ SQLite per dataset (reviews, snapshots, sandbox log)
                  v
        React app (frontend/)  — default http://127.0.0.1:8001
```

### API (`/api/v1`)

`health`, `dataset`, `squad`, `athletes/{id}`, `athletes/{id}/prediction`, `simulate`, `check-ins`, `alerts` (GET, PATCH), `replay`, `replay/outcome`, `metrics`, `players` (search) and `scenario` (what-if). Past-only by construction; outcomes appear only through the explicit reveal endpoint.

### Key switches

| Setting | Value |
|---|---|
| API | `127.0.0.1:8001` (loopback only) |
| Vite dev server | `127.0.0.1:5174` (strict port) |
| Default dataset | `data/synthetic/season_2025_26` |
| `ATHLETEGUARD_DATASET` | dataset folder to serve |
| `ATHLETEGUARD_DB` | override SQLite path (default `data/athleteguard_<dataset>.sqlite`) |

---

## 8. Folder map

| Path | Contents |
|---|---|
| `backend/` | `main.py` (API routes), `dataset_service.py` (dataset-driven service), `database.py`, `schemas.py` |
| `ml/` | shared modelling library: reference-data loader, past-only features, endpoints, model pipeline, calibration, uncertainty, SHAP, metrics, scorer |
| `synth/` | `fit`, `generate`, `features`, `quality`, `ingest`, `scoring`, `train_bundle`, `modeling`, `dictionary`, `manifest`, `profile_soccermon`, `profile_caribou`, `names`, `common` |
| `frontend/src/` | pages, components, adapters (roster identities), tactics board, styles |
| `frontend/e2e/` | `demo.spec.ts` (all eight modules), `perf.spec.ts` |
| `data/synthetic/` | config, fitted parameters, source manifest, feature dictionary, the default `season_2025_26` dataset (other dataset folders are git-ignored) |
| `data/templates/` | CSV templates and a worked example |
| `data/reference/` | third-party snapshots (git-ignored) |
| `data/raw`, `data/processed` | public reference data for re-fitting the generator (git-ignored, read-only) |
| `reports/` | reference audit, generator design, data-quality reports, archive of earlier results |
| `docs/` | `DATA_CONTRACT.md`, coding skills |
| `tests/` | `test_core.py` (past-only features, labels, policy), `test_synth_phase1.py`, `test_synth_pipeline.py` |

---

## 9. How to run

All commands are Windows PowerShell from the project folder.

```powershell
# Start the website on the synthetic season (dataset included; build the frontend once: cd frontend; npm ci; npm run build)
.\.venv\Scripts\python.exe scripts/start.py            # http://127.0.0.1:8001

# Rebuild the demonstration dataset from scratch (roughly 10-15 minutes)
.\.venv\Scripts\python.exe -m synth.generate --profile mvp --out season_2025_26
.\.venv\Scripts\python.exe -m synth.features --run season_2025_26
.\.venv\Scripts\python.exe -m synth.train_bundle --run season_2025_26

# Tests
.\.venv\Scripts\python.exe -m pytest -q                # 41 tests
cd frontend; npm run test:unit; npx playwright test    # set $env:PW_CHROMIUM if Playwright's own browser is absent
```

The README has the full rebuild including the four sensitivity seasons used by the injury-stability table.

---

## 10. Verification status (as run on 2026-12-11)

| Check | Result |
|---|---|
| pytest | 41 passed |
| Frontend build, unit tests | pass, 13/13 |
| Playwright `demo.spec.ts` | 8/8 on all eight modules, plus a 390 px phone viewport (last run 2026-12-06) |
| Scorer vs reference predictor | 0 mismatches |
| Online features vs batch panel | identical |

---

## 11. Honest limitations

1. **No real athlete has ever been scored by these models.** All performance numbers are on simulated players.
2. **Real-world skill is unknown.** On real self-reported readiness data, this kind of model has reached only about 0.56 AUROC, below the 0.70 research target.
3. **The injury score is not reliable.** There is no licensed injury-history source; injuries follow assumed hazards, so the model learns the assumptions. The four placeholder assumptions (injury rate, risk multipliers, durations, illness rate) have not been replaced with justified values.
4. **Domain shift:** match patterns come from men's Danish football and are applied to a women's cohort. Squads are about 24 players versus about 34 listed per Danish club, which inflates starting shares.
5. **Realism checks are partly in-sample** (compared with the data the generator was fitted on).
6. **Synthetic data did not help on real data** in the one test done (intervals overlap).
7. **Late-season "Elevated" share** rises because injury histories accumulate; the threshold was fixed in advance and deliberately not retuned after seeing test results.
8. **Not production-ready:** no authentication, local use only, no privacy review. Club data would need data-protection handling.

---

## 12. Key decisions made

| Decision | Choice | Why |
|---|---|---|
| Generator fit data | One SoccerMon team-season only | Keeps the remaining real data as untouched holdouts |
| Cohort | Fictional elite women's squads | Matches SoccerMon, where the readiness signal comes from |
| Readiness target | 3-day readiness dip | A short-horizon, observable self-report endpoint |
| IDs | `AG-SYN-######` with an explicit `team_id` column | Avoids parsing team from an ID |
| Timeline | Real dates, July to June season | Realistic calendar; one 365-day year |
| Injury source | Assumptions, no salimt data | No licence found |
| Injury threshold | 90th percentile of the policy block, fixed in advance | A calibration-block variant was tried and reverted: choosing after seeing holdout shares would be tuning on the holdout |
| Product shape | Dataset folder + importer | Real club data replaces synthetic data without website changes |

---

## 13. Suggested next steps

1. Replace the four injury and illness placeholders with values you can justify, or obtain licensed injury data.
2. Pilot with one real club season through the ingest path; treat results as validation.
3. Re-run the real-holdout utility check on the 2025/26 dataset before claiming any benefit from synthetic data.
4. Run a 3D tactics view and accessibility check against the current frontend.
5. Larger generator profiles (1,000 × 730 days, 5,000 × 365 days) have not been run.

---

## 14. References

- Midoglu et al. (2024). *A large-scale multivariate soccer athlete health, performance, and position monitoring dataset.* Scientific Data 11, 553. https://doi.org/10.1038/s41597-024-03386-x (dataset: https://doi.org/10.5281/zenodo.10033832, CC BY 4.0)
- dcaribou/transfermarkt-datasets: https://github.com/dcaribou/transfermarkt-datasets (CC0-1.0)
- Project documents: [BUILD_STATUS.md](BUILD_STATUS.md), [README.md](README.md), [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md), [reports/phase1_reference.md](reports/phase1_reference.md), [reports/generator_design.md](reports/generator_design.md)
