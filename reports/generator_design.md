# Synthetic generator design (Phase 1 freeze, AthleteGuard AI 2.0)

Status: design only; nothing generated. Contracts: `data/synthetic/feature_dictionary.csv` (138 fields, from `synth/dictionary.py`), `data/synthetic/generator_config.json`, `data/synthetic/source_manifest.json`. Evidence: `reports/phase1_reference.md`.

## Fixed decisions (owner-approved 2026-12-06)

- Generator parameters fitted on SoccerMon TeamA 2020 only; Caribou DK1 2020–2023; DK1 2024 and SoccerMon TeamA 2021/TeamB are real holdouts.
- Fictional elite women's cohort. IDs `AG-SYN-######`, teams `AG-SYN-T##` in an explicit `team_id` column.
- Synthetic readiness experiment uses `readiness_decline_3d` via `ml.endpoints.build_labels`; features via `ml.feature_engineering.feature_calendar`.
- Fictional timeline starting 2030-01-06, calendar-year seasons (history resets at year boundaries). Superseded: the 2025/26 dataset uses real dates and a July season start.
- salimt blocked; injury hazard is an assumption.

## Module pipeline (`synth/`, one seed, deterministic order)

| # | Module | Inputs | Output table | Provenance |
|---|---|---|---|---|
| 1 | `profiles` | config cohort, CA position/foot/age shape | players, latent_players | IDENTITY / CA / ASSUMPTION |
| 2 | `fixtures` | CA rest-day and density templates | fixtures (one per team per day max) | CA + A2 |
| 3 | `availability` (day loop, part 1) | yesterday's state, A3–A5 hazards | injury_events, illness, availability_status | ASSUMPTION |
| 4 | `selection` | availability, position, player start propensity | appearances (role, minutes, counts) | CA |
| 5 | `training` | weekday SM rates, schedule, availability | training_sessions (match day = one match session) | SM + A1/A8 |
| 6 | `wellness` | latent AR state, player effects, yesterday's load, injury state | wellness_daily values | SM + A6 |
| 7 | `reporting` | Markov propensity, availability | wellness_report_present, mask | SM + A7 |
| 8 | `features` | exported history only | player_day_features (52 readiness + match/injury extras) | DERIVED |
| 9 | `labels` | future outcomes | labels (separate table) | DERIVED |
| 10 | `quality` | all tables | reports/data_quality.md | — |

Modules 3–7 run as one day-by-day loop per team so that state, availability and schedule stay consistent. Features and labels are computed only after the whole history exists, from exported (masked) records. Latent states, hazards and generator truth such as rest days never reach the feature builder.

## Wellness model (per player, per field)

`latent_t = player_mean + phi * (latent_{t-1} - player_mean) + weekly_t + shared_shock_t + beta_load * load_z_{t-1} + injury_effect_t + noise`

- player_mean and within-SD drawn from the SM between-athlete distributions.
- phi and the weekly component chosen to match SM lag-1 and lag-7 ACF.
- shared_shock: multivariate normal matching the SM within-athlete correlation matrix.
- beta_load calibrated so simulated corr(load_z_t, next-day deviation) matches SM (readiness −0.25, fatigue −0.15, soreness −0.13).
- Discretised to SM levels by quantile mapping onto each player's level distribution; sleep duration snapped to the SM half-hour grid.

## Integrity tests (must pass before scaling past debug)

Unique (player_id, date); keys and foreign keys valid; every row is_synthetic; scale bounds; nonnegative minutes/load; at most one fixture per team per day; minutes > 0 only on own team's fixture days and only when available; starters ≤ 11 per fixture; no load or minutes while injured; return_date > onset; age increases by date; derived features equal a recomputation from raw tables; no generator-internal or forbidden column in feature/label exports; no real SoccerMon or Caribou ID, name or complete trajectory copied (exact-sequence duplicate check against SM fit data).

## Fidelity tests (synthetic vs real fit partition, then vs real holdout)

Per SM field: level proportions, between/within SD, ICC, ACF lags 1–7, within-athlete correlation matrix, load→next-day correlations, Markov reporting rates, gap-length distribution, weekday patterns, readiness quality-gate abstention rate. Per CA template: matches per team-season, rest-day distribution, ≤3-day share, role proportions, full-90 share by position, start-share distribution. Report distances (e.g. KS / total variation) with the real fit-vs-holdout distance as the yardstick. Cross-source links (A1–A8) cannot be validated; vary them in sensitivity runs including a null-effect scenario.

## Leakage rules

Labels only from `labels` table; latent/hazard/return/duration columns never exported to models; features from records dated < t; injured days excluded from onset negatives; model splits by fictional team and time; scenario/seed/version never model inputs.

## Integration notes for Phase 3 (not started)

The shared feature builder derives `team_id` from the ID prefix internally, so the synthetic pipeline overwrites that column after calling it and always supplies team_id explicitly. Synthetic data must never be written to `data/processed/` (read-only reference tables).

## Phase 2 implementation changes (2026-12-06, after debug and MVP fidelity checks)

These changes were made because fidelity checks against the real fit partition failed; each is data-driven, not tuned to a model result.

- Wellness latent = slow "form" AR(1) (phi 0.95) + fast AR(1), weights solved from SM lag-1 and lag-7 ACF. A single AR(1) gave lag-7 ACF ≈ 0 vs real 0.18–0.23.
- Latent ACF, within-SD, correlations and load response are divided by a per-field rounding-attenuation factor, because discretising to 1–5 / 1–10 adds noise.
- 1–5 / 1–10 fields are discretised with thresholds matched to SM level proportions (keeps each player's rank order; fixes bounded/skewed shapes such as soreness).
- Player means are re-centred by the expected absence fraction, and reporting probabilities scaled up by the same fraction, because the real statistics already include injured/absent days and A6/A7 effects are added on top.
- Missed-report gaps: two-type geometric mixture fitted by grid MLE on SM gap lengths ≤ 60 days (91% short lapses with daily return 0.72, 9% longer absences with 0.12).
- League rounds use the DK1 rest-day distribution with a 3-day minimum (an earlier 5-day minimum understated congestion). Formations are drawn around DK1 mean starters per position (D 4.3, M 3.1, A 2.6); substitutions weight starters by (1 − full90)/√full90 and substitute minutes come from the DK1 grid.
- A6 now runs from current latent readiness to future hazard (no look-ahead), as recorded in generator_config.json.

Known, accepted differences (documented in reports/data_quality_mvp.md): sleep-duration lag-1 ACF is too high (real sleep autocorrelation is weekly rather than persistent); synthetic start shares are higher than DK1 because squads are ~24 players (SoccerMon-like) vs ~34 listed per DK1 club-season; matches per team-season median 29 vs 27.

## Owner sign-off needed before Phase 2 (resolved)

Owner approved all phases on 2026-12-06; the A3–A5 defaults below remain placeholders and are reported with null/strong sensitivity runs.

The A3–A5 default numbers in generator_config.json (injury base rate 1.0 onsets per player-season, risk ratios 1.3–2.0, durations 7/35 days, illness 1/season) are placeholders, not estimates from data.
