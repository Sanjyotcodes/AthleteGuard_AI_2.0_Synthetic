# Using AthleteGuard AI with your own club data

The website, the feature builder and the models never read the demonstration data directly. They read a **dataset folder in a fixed format**. The synthetic 2025/26 season is one such folder. A club's records, converted with the importer below, become another. Every page works the same with either.

## What you need

At least one full season, ideally with around 20 or more players who report regularly. Real injury records with start and return dates are needed before the injury score can be trusted.

Put these CSV files in one folder. Header-only templates are in `data/templates/`, and a complete small example (one fictional squad, 90 days) is in `data/templates/example/`.

| File | One row per | Required columns | Optional columns |
|---|---|---|---|
| `players.csv` | player | `player_id`, `player_name`, `team_id`, `team_name`, `position` (Goalkeeper / Defender / Midfield / Attack) | `sub_position`, `date_of_birth`, `preferred_foot`, `height_cm`, `shirt_number` |
| `wellness.csv` | player per day they answered the morning questionnaire | `player_id`, `date`, `readiness` (1–10) | `fatigue`, `sleep_quality`, `soreness`, `stress`, `mood` (1–5, 5 = best); `sleep_duration_hours` |
| `training_sessions.csv` | session (training or match) | `player_id`, `date`, `duration_min`, `rpe` (0–10) | `session_type` |
| `fixtures.csv` | team per match | `fixture_id`, `team_id`, `match_date` | `competition_type`, `opponent`, `home` |
| `appearances.csv` | player per match | `fixture_id`, `player_id`, `minutes_played` | `match_role`, `goals`, `assists`, `yellow_cards`, `red_cards` |
| `injuries.csv` | injury | `player_id`, `injury_onset_date` | `return_date` (blank = still out), `injury_body_area`, `severity` |
| `illnesses.csv` (optional) | illness episode | `player_id`, `illness_onset_date`, `days_ill` | `symptoms` |
| `dataset_protocol.json` | — | which teams and dates train the models and which test them (copy `data/templates/dataset_protocol.json`) | |

Rules:
- Dates are written `YYYY-MM-DD`.
- Blank cells mean "missing", never zero.
- A day with no questionnaire is simply absent from `wellness.csv`.
- Training load is calculated as RPE × minutes. Do not pre-sum it.

## Four steps (Windows PowerShell, from the project folder)

```powershell
# 1. Check and convert. Stops with a clear list of problems (missing columns, bad dates, out-of-range scores, unknown players).
.\.venv\Scripts\python.exe -m synth.ingest --source D:\club_exports\2026 --out data\datasets\club_2026
# 2. Build the daily model inputs (only past information for each day).
.\.venv\Scripts\python.exe -m synth.features --run data\datasets\club_2026
# 3. Train, lock and test the models on the club's own data (readiness + injury).
.\.venv\Scripts\python.exe -m synth.train_bundle --run data\datasets\club_2026
# 4. Open the dashboard on that dataset.
$env:ATHLETEGUARD_DATASET = "data\datasets\club_2026"; .\.venv\Scripts\python.exe scripts\start.py
```

The importer is tested end to end. `tests/test_synth_pipeline.py::test_ingest_round_trip_reproduces_features` exports a dataset to these CSVs, imports it again, and checks that the model inputs are identical.

## Important

- Models trained on the fictional players are **never** used for real athletes. Step 3 retrains everything on the club's data and records the test results that appear in Model lab.
- Treat the first season as a validation period. Check Model lab before relying on any score.
- Club data stays on the local machine. `data/datasets/` should be kept out of version control (add it to `.gitignore`) and handled under the club's data-protection rules.
- These are decision-support signals, not diagnoses, medical clearance or playing-time prescriptions.
