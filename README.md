# AthleteGuard AI 2.0 — synthetic season

A local React + FastAPI prototype for football (soccer) sports-science staff, demonstrated on a **fully synthetic 2025/26 season: 500 fictional players in 21 fictional teams, 1 July 2025 to 30 June 2026**. No real athlete appears anywhere in the website or the dataset; every record carries `is_synthetic=true`.

Each morning it uses only data recorded **before** that morning to estimate, per player:

1. **3-day readiness dip**: the chance that self-reported readiness falls at least one standard deviation below the player's own 28-day average on one of the next three days (calibrated probability, uncertainty set, Alert/Watch/Routine status, SHAP explanation).
2. **7-day new-injury score** (experimental): a logistic-regression score for a new injury within a week.

**Research prototype: not a diagnosis, medical clearance, playing-time recommendation or injury-prevention tool.** Results measured on synthetic players describe the simulator, not real-world accuracy.

For the full write-up (data, generator, models, results, limitations) see [SUMMARY.md](SUMMARY.md).

## Quick start (Windows PowerShell)

Needs **Python 3.11 (64-bit)** and **Node.js 20+** (to build the frontend once).

```powershell
git clone https://github.com/Sanjyotcodes/AthleteGuard_AI_2.0_Synthetic.git
cd AthleteGuard_AI_2.0_Synthetic
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
cd frontend; npm ci; npm run build; cd ..
.\.venv\Scripts\python.exe scripts/start.py          # http://127.0.0.1:8001
```

The default dataset (`data/synthetic/season_2025_26`, about 20 MB, with its locked models) is included in the repository, so nothing needs to be generated. The local SQLite database (review notes, check-ins) is created on first start. Use `scripts/start.py --port 8010` if port 8001 is busy.

macOS / Linux: `python3.11 -m venv .venv`, `.venv/bin/python -m pip install -r requirements-lock.txt`, build the frontend as above, then `.venv/bin/python scripts/start.py`.

Frontend development server (hot reload, proxies to the API on 8001): `cd frontend; npm run dev` → http://127.0.0.1:5174.

## What the website shows

| Module | What staff see |
|---|---|
| Squad overview | Alert / Watch / Routine / Not-enough-data counts, injury-score Elevated count, availability, readiness trend and the roster table |
| Athletes | Search all 500 players; profile with history, scores, injuries, matches and an AI-analysis tab (SHAP for readiness, exact additive breakdown for injury) |
| Tactics board | 2D/3D planning board populated from the roster |
| Check-in & what-if | Enter a check-in or change sleep, load, matches or rest and see both scores respond; history is never changed |
| Review queue | Listed players with "why listed" and persistent staff notes |
| Season replay | Step day by day; future outcomes stay hidden until an explicit "Reveal" |
| Model lab | Held-out results, calibration and ROC curves, baselines and the injury model's stability table, all labelled as measured on simulated players |
| Dataset & methods | Counts, quality checks, sources and licences, assumptions, data dictionary and the training/testing protocol |

## How the dataset is built

```
data/synthetic/generator_config.json ─┐
data/synthetic/fitted_params.json ────┴─ synth.generate ─> dataset folder ─> synth.features ─> synth.train_bundle ─> website
                                                              ^
                                     club CSVs ─> synth.ingest┘
```

- `synth.generate` is a deterministic day-by-day simulator of fixtures, lineups, training, wellness answers, reporting behaviour, injuries and illness.
- Its parameters (`fitted_params.json`) are aggregate statistics only, fitted from public reference data (see **Data sources**). No individual real record is copied; quality checks confirm no real ID, name or readiness sequence appears.
- Injury and illness rates are stated **assumptions** in `generator_config.json`, not data estimates.
- `synth.train_bundle` trains classical models (logistic regression / XGBoost, sigmoid calibration, MAPIE conformal sets, SHAP) and **locks them before** held-out evaluation.

Rebuild the default dataset (about 10–15 minutes; only the files already in the repository are needed):

```powershell
.\.venv\Scripts\python.exe -m synth.generate --profile mvp --out season_2025_26
.\.venv\Scripts\python.exe -m synth.features --run season_2025_26
# optional sensitivity seasons for the injury model's stability table
foreach ($a in @("null_injury:--scenario null_injury","strong_injury:--scenario strong_injury","seed11:--seed 11","seed23:--seed 23")) {
  $n,$f = $a.Split(":"); .\.venv\Scripts\python.exe -m synth.generate --profile mvp $f.Split(" ") --out "season_2025_26_$n"; .\.venv\Scripts\python.exe -m synth.features --run "season_2025_26_$n" }
.\.venv\Scripts\python.exe -m synth.train_bundle --run season_2025_26 --sensitivity season_2025_26_null_injury season_2025_26_strong_injury season_2025_26_seed11 season_2025_26_seed23
```

Re-fitting the generator parameters themselves (`synth.fit`, `synth.quality`) needs the public reference downloads described in [SUMMARY.md](SUMMARY.md#2-data-sources); this is optional.

## Using your own club data

The website serves **one dataset folder in a fixed format**, so club data can replace the synthetic season without changing the website. Contract and templates: [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md), `data/templates/`.

```powershell
.\.venv\Scripts\python.exe -m synth.ingest --source <csv folder> --out data/datasets/<name>
.\.venv\Scripts\python.exe -m synth.features --run data/datasets/<name>
.\.venv\Scripts\python.exe -m synth.train_bundle --run data/datasets/<name>
$env:ATHLETEGUARD_DATASET = "data\datasets\<name>"; .\.venv\Scripts\python.exe scripts/start.py
```

Models trained on fictional players are never used for real athletes: always retrain on the club's own data. `data/datasets/` is git-ignored; keep club data local.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q        # past-only features, generator, ingest round trip, locked models, API
cd frontend; npm run test:unit; npx playwright test demo   # Playwright needs the app running on 8001
```

## Data sources

| Source | Licence | Use |
|---|---|---|
| SoccerMon subjective data (Midoglu et al. 2024, [doi:10.5281/zenodo.10033832](https://doi.org/10.5281/zenodo.10033832)) | CC BY 4.0 | Aggregate wellness, training and reporting patterns for the generator |
| [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) | CC0-1.0 | Aggregate fixture density, roles and minutes (Danish Superliga) |

Reference downloads stay local (`data/raw/`, `data/reference/`, git-ignored). See [DATA_LICENSE.md](DATA_LICENSE.md).
