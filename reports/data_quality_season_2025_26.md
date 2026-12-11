# Synthetic data quality — run `season_2025_26`

Generated 2026-12-06T09:35:55+00:00 · version syn-0.1.0 · scenario `default` · seed 20261206 · timeline 2025-07-01 to 2026-06-30.

All rows are synthetic (`is_synthetic=true`). Fidelity compares against real fit partitions only; cross-source links are assumptions and cannot be validated here.

## Integrity

49/49 checks pass.

| Check | Pass | Detail |
|---|---|---|
| unique_player_day_wellness | yes |  |
| unique_player_day_features | yes |  |
| unique_player_ids | yes |  |
| fk_player_wellness | yes | 0 |
| fk_player_appearances | yes | 0 |
| fk_player_sessions | yes | 0 |
| fk_player_injuries | yes | 0 |
| fk_player_features | yes | 0 |
| fk_player_labels | yes | 0 |
| fk_fixture_appearances | yes |  |
| team_consistency | yes |  |
| is_synthetic_players | yes |  |
| is_synthetic_teams | yes |  |
| is_synthetic_fixtures | yes |  |
| is_synthetic_appearances | yes |  |
| is_synthetic_training_sessions | yes |  |
| is_synthetic_wellness_daily | yes |  |
| is_synthetic_injury_events | yes |  |
| is_synthetic_illness_events | yes |  |
| is_synthetic_features | yes |  |
| is_synthetic_labels | yes |  |
| bounds_readiness | yes | [1.0, 10.0] |
| bounds_fatigue | yes | [1.0, 5.0] |
| bounds_sleep_quality | yes | [1.0, 5.0] |
| bounds_sleep_duration_hours | yes | [2.5, 12.0] |
| bounds_soreness | yes | [1.0, 5.0] |
| bounds_stress | yes | [1.0, 5.0] |
| bounds_mood | yes | [1.0, 5.0] |
| values_only_when_reported | yes |  |
| fatigue_burden_derivation | yes |  |
| nonnegative_minutes | yes |  |
| srpe_derivation | yes |  |
| load_equals_logged_srpe | yes | {'load_days': 112556, 'logged_days': 112556} |
| one_fixture_per_team_day | yes |  |
| max_11_starters | yes | 11 |
| minutes_only_on_own_fixtures | yes |  |
| no_minutes_while_unavailable | yes | 0 |
| no_sessions_while_unavailable | yes | 0 |
| injury_return_after_onset | yes |  |
| no_overlapping_injury_episodes | yes | 0 |
| availability_matches_injury_events | yes | {'event_days': 14222, 'status_days': 14222} |
| age_progresses | yes |  |
| v1_features_batch_equals_asof | yes | 0.0 |
| no_forbidden_columns_in_features | yes | ['player_id', 'team_id'] |
| no_label_columns_in_features | yes |  |
| no_soccermon_ids | yes |  |
| no_caribou_name_matches | yes | [] |
| no_copied_28day_readiness_sequences | yes | 0 |
| info_14day_chance_collisions | yes | 26 low-variety 14-day sequences coincide by chance (informational; generator never sees raw sequences) |

## Fidelity

Yardstick: SM = difference between two random halves of real TeamA 2020 athletes; CA = DK1 2024 holdout vs DK1 2020–2023. A row is flagged when |synthetic − real| exceeds max(2 × yardstick, 0.05).

70/75 statistics within tolerance.

| Domain | Statistic | Real | Synthetic | Abs diff | Yardstick | OK |
|---|---|---|---|---|---|---|
| SM | readiness.mean | 6.682 | 6.749 | 0.067 | 0.262 | yes |
| SM | readiness.between_sd | 0.785 | 0.797 | 0.012 | 0.428 | yes |
| SM | readiness.within_sd | 1.180 | 1.172 | 0.008 | 0.246 | yes |
| SM | readiness.icc | 0.307 | 0.316 | 0.010 | 0.149 | yes |
| SM | readiness.acf1 | 0.277 | 0.267 | 0.010 | 0.057 | yes |
| SM | readiness.acf7 | 0.199 | 0.181 | 0.018 | 0.023 | yes |
| SM | readiness.load_beta | -0.252 | -0.270 | 0.018 | 0.064 | yes |
| SM | readiness.level_TV | 0.000 | 0.027 | 0.027 | 0.159 | yes |
| SM | fatigue.mean | 3.092 | 3.082 | 0.010 | 0.028 | yes |
| SM | fatigue.between_sd | 0.329 | 0.299 | 0.030 | 0.078 | yes |
| SM | fatigue.within_sd | 0.577 | 0.541 | 0.037 | 0.140 | yes |
| SM | fatigue.icc | 0.245 | 0.234 | 0.011 | 0.182 | yes |
| SM | fatigue.acf1 | 0.181 | 0.165 | 0.016 | 0.036 | yes |
| SM | fatigue.acf7 | 0.083 | 0.066 | 0.017 | 0.007 | yes |
| SM | fatigue.load_beta | -0.149 | -0.155 | 0.005 | 0.010 | yes |
| SM | fatigue.level_TV | 0.000 | 0.041 | 0.041 | 0.069 | yes |
| SM | sleep_quality.mean | 3.397 | 3.411 | 0.014 | 0.168 | yes |
| SM | sleep_quality.between_sd | 0.334 | 0.322 | 0.012 | 0.080 | yes |
| SM | sleep_quality.within_sd | 0.684 | 0.665 | 0.019 | 0.101 | yes |
| SM | sleep_quality.icc | 0.193 | 0.190 | 0.003 | 0.120 | yes |
| SM | sleep_quality.acf1 | 0.137 | 0.123 | 0.014 | 0.004 | yes |
| SM | sleep_quality.acf7 | 0.086 | 0.073 | 0.013 | 0.026 | yes |
| SM | sleep_quality.load_beta | -0.036 | -0.040 | 0.004 | 0.029 | yes |
| SM | sleep_quality.level_TV | 0.000 | 0.011 | 0.011 | 0.105 | yes |
| SM | sleep_duration_hours.mean | 8.252 | 8.257 | 0.005 | 0.284 | yes |
| SM | sleep_duration_hours.between_sd | 0.453 | 0.468 | 0.015 | 0.045 | yes |
| SM | sleep_duration_hours.within_sd | 0.866 | 0.870 | 0.004 | 0.033 | yes |
| SM | sleep_duration_hours.icc | 0.215 | 0.225 | 0.010 | 0.046 | yes |
| SM | sleep_duration_hours.acf1 | 0.065 | 0.154 | 0.090 | 0.027 | **no** |
| SM | sleep_duration_hours.acf7 | 0.125 | 0.107 | 0.018 | 0.069 | yes |
| SM | sleep_duration_hours.load_beta | -0.018 | -0.016 | 0.002 | 0.027 | yes |
| SM | soreness.mean | 2.782 | 2.815 | 0.034 | 0.028 | yes |
| SM | soreness.between_sd | 0.436 | 0.434 | 0.002 | 0.078 | yes |
| SM | soreness.within_sd | 0.683 | 0.660 | 0.023 | 0.064 | yes |
| SM | soreness.icc | 0.289 | 0.302 | 0.012 | 0.112 | yes |
| SM | soreness.acf1 | 0.363 | 0.359 | 0.003 | 0.045 | yes |
| SM | soreness.acf7 | 0.101 | 0.104 | 0.003 | 0.075 | yes |
| SM | soreness.load_beta | -0.133 | -0.140 | 0.007 | 0.033 | yes |
| SM | soreness.level_TV | 0.000 | 0.023 | 0.023 | 0.013 | yes |
| SM | stress.mean | 3.217 | 3.176 | 0.042 | 0.070 | yes |
| SM | stress.between_sd | 0.412 | 0.419 | 0.007 | 0.228 | yes |
| SM | stress.within_sd | 0.604 | 0.572 | 0.031 | 0.106 | yes |
| SM | stress.icc | 0.318 | 0.349 | 0.031 | 0.308 | yes |
| SM | stress.acf1 | 0.412 | 0.388 | 0.024 | 0.127 | yes |
| SM | stress.acf7 | 0.228 | 0.197 | 0.031 | 0.078 | yes |
| SM | stress.load_beta | 0.076 | 0.077 | 0.001 | 0.026 | yes |
| SM | stress.level_TV | 0.000 | 0.028 | 0.028 | 0.077 | yes |
| SM | mood.mean | 3.479 | 3.439 | 0.040 | 0.021 | yes |
| SM | mood.between_sd | 0.382 | 0.382 | 0.001 | 0.201 | yes |
| SM | mood.within_sd | 0.542 | 0.525 | 0.017 | 0.136 | yes |
| SM | mood.icc | 0.331 | 0.346 | 0.015 | 0.337 | yes |
| SM | mood.acf1 | 0.317 | 0.305 | 0.013 | 0.038 | yes |
| SM | mood.acf7 | 0.181 | 0.164 | 0.017 | 0.051 | yes |
| SM | mood.load_beta | 0.005 | 0.006 | 0.002 | 0.040 | yes |
| SM | mood.level_TV | 0.000 | 0.024 | 0.024 | 0.051 | yes |
| SM | within_corr.mean_abs_diff | 0.000 | 0.025 | 0.025 | 0.069 | yes |
| SM | reporting.p_rr | 0.884 | 0.868 | 0.016 | 0.012 | yes |
| SM | reporting.p_rm | 0.315 | 0.474 | 0.159 | 0.217 | yes |
| SM | reporting.report_rate | 0.732 | 0.782 | 0.050 | 0.110 | yes |
| SM | reporting.gap_length_TV | 0.000 | 0.051 | 0.051 | 0.063 | yes |
| SM | training.session_day_rate | 0.676 | 0.615 | 0.061 | 0.072 | yes |
| SM | endpoint.eligible_rate | 0.658 | 0.695 | 0.037 | 0.109 | yes |
| SM | endpoint.readiness_decline_3d_prevalence_eligible | 0.404 | 0.440 | 0.035 | 0.020 | yes |
| CA | matches_per_team_season_p50 | 27.000 | 14.500 | 12.500 | 0.500 | **no** |
| CA | share_rest_le_3_days | 0.181 | 0.075 | 0.106 | 0.001 | **no** |
| CA | role_starter | 0.573 | 0.553 | 0.020 | 0.027 | yes |
| CA | role_sub_used | 0.212 | 0.207 | 0.005 | 0.007 | yes |
| CA | role_unused_sub | 0.215 | 0.240 | 0.025 | 0.019 | yes |
| CA | full90_Goalkeeper | 0.955 | 0.950 | 0.006 | 0.004 | yes |
| CA | full90_Defender | 0.721 | 0.750 | 0.029 | 0.013 | yes |
| CA | full90_Midfield | 0.523 | 0.567 | 0.044 | 0.034 | yes |
| CA | full90_Attack | 0.337 | 0.370 | 0.033 | 0.034 | yes |
| CA | sub_minutes_p50 | 18.000 | 18.000 | 0.000 | 1.000 | yes |
| CA | start_share_p50 | 0.208 | 0.364 | 0.155 | 0.005 | **no** |
| CA | start_share_p75 | 0.569 | 0.882 | 0.313 | 0.005 | **no** |

## Simulated events (assumption-driven)

```
{
 "injury_onsets": 784,
 "injury_onsets_per_player_year": 1.5690739726027398,
 "illness_episodes_per_player_year": 0.8545849315068493,
 "injury_severity": {
  "minor": 0.712,
  "major": 0.288
 },
 "median_days_missed": 11.0,
 "note": "Injury/illness rates follow assumptions A3-A5; there is no permitted real reference to compare with."
}
```