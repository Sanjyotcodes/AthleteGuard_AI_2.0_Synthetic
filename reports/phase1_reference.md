# Phase 1 — real reference audit (AthleteGuard AI 2.0)

Date: 2026-12-06. Machine-readable sources: `reports/reference/soccermon_profile.json`, `reports/reference/caribou_profile.json`, `data/synthetic/source_manifest.json`. Regenerate with `python -m synth.profile_soccermon`, `python -m synth.profile_caribou`, `python -m synth.manifest`.

All statistics below are real-data reference values used to *parameterise* a simulator. They are not properties of the synthetic players and not evidence of causal effects.

## Sources and gates

| ID | Source | Status | Partition used for fitting |
|---|---|---|---|
| SM | SoccerMon subjective.zip (CC BY 4.0), MD5 matches the published value | used | TeamA 2020 only (23 athletes, 5,912 athlete-days). TeamA 2021 and TeamB untouched. |
| CA | dcaribou/transfermarkt-datasets (repo CC0-1.0), per-table CSV snapshot 2026-09-05, SHA-256 recorded | used for aggregate exposure templates | Danish Superliga (DK1) clubs 2020–2023, all their tracked competitions; 2024 held out |
| TI | salimt/football-datasets injuries | **blocked** | GitHub API reports no licence. Not downloaded. Injury hazard is an explicit assumption. |

Why DK1: it is the nearest Scandinavian league with complete appearance and lineup coverage. Caribou has no appearance rows for Norway (NO1) or Sweden (SE1). 2020+ seasons match the five-substitute era of SoccerMon's 2020–21 seasons. Caribou covers men's competitions only, so every exposure pattern carries a domain-shift label.

## SoccerMon (TeamA 2020)

**Coverage:** 2020-01-28 to 2020-12-31. Membership 155–339 days per athlete (median 286). Wellness report rate 73.2% of membership days.

**Per-field structure** (raw source orientation; within-SD is the mean within-athlete SD):

| Field | Grand mean | Between-athlete SD | Within-athlete SD | ICC | ACF lag 1 | ACF lag 7 |
|---|---|---|---|---|---|---|
| readiness (1–10) | 6.68 | 0.79 | 1.18 | 0.31 | 0.28 | 0.20 |
| fatigue (1–5) | 3.09 | 0.33 | 0.58 | 0.25 | 0.18 | 0.08 |
| sleep_quality (1–5) | 3.40 | 0.33 | 0.68 | 0.19 | 0.14 | 0.09 |
| sleep_duration_hours | 8.25 | 0.45 | 0.87 | 0.22 | 0.07 | 0.13 |
| soreness (1–5) | 2.78 | 0.44 | 0.68 | 0.29 | 0.36 | 0.10 |
| stress (1–5) | 3.22 | 0.41 | 0.60 | 0.32 | 0.41 | 0.23 |
| mood (1–5) | 3.48 | 0.38 | 0.54 | 0.33 | 0.32 | 0.18 |

Readiness is concentrated on 5–8 (88.7% of reports). Readiness autocorrelation is weak day-to-day (0.28) with a weekly echo at lag 7 (0.20), consistent with a training-week cycle.

**Scale polarity evidence (not verification):** within-athlete correlations with readiness are positive for fatigue (0.46), soreness (0.31), mood (0.21), sleep quality (0.13) and stress (0.09). Higher daily load is followed by lower next-day fatigue (−0.15) and soreness (−0.13) scores. Both patterns fit a "higher = better" orientation for all 1–5 fields, as the models already assume for fatigue. Soreness/stress/mood are kept out of the model; the generator preserves source orientation and does not invert them.

**Load → next-day wellness (observational, within-athlete):** load z-score on day t vs next-day deviation: readiness −0.25 (n = 3,415), fatigue −0.15, soreness −0.13, sleep quality −0.04, stress +0.08. This is the only load–wellness link the generator takes from data; it is confounded by the training schedule.

**Reporting:** P(report | reported yesterday) = 0.884; P(report | missed yesterday) = 0.315. 507 missing gaps inside membership windows: 344 are a single day, p95 = 6 days, maximum 235 days. Report rate falls slightly from Monday (0.76) to Sunday (0.70).

**Training:** 84.4% of session days have one session, 15.0% two. Duration median 70 min (p5 30, p95 110). RPE mostly 3–7. sRPE = RPE × duration exactly. RPE–duration correlation 0.40. Session-day rate by weekday: 0.66–0.78 Monday–Saturday, 0.44 Sunday; mean load highest on Wednesday (651 AU). A day without a session record cannot be told apart from rest, so the pipeline keeps it missing.

**Archive's precomputed load files** (not used by the pipeline; checked to document conventions): simple rolling statistics with zero-filled no-session days reproduce them best. Share of values within 0.01: weekly load (7-day sum) 98.1%, ATL (7-day mean) 97.6%, CTL28 97.1%, CTL42 96.6%, monotony (ddof 0) 95.2%; all EWMA variants ≤ 33%. Daily load from session.json matches the archive's daily_load on 99.6% of 3,995 session-days (max difference 1,440 AU, unexplained). The residual 2–5% mismatch is not resolved.

**Injury, illness, game performance (fit partition):**
- Injury: 139 report rows → 275 body-site entries from 11 of 23 athletes. Very concentrated: one athlete has 167 entries (daily repeats of an ongoing complaint). Severity minor 73% / major 27%. Top sites: right knee 24%, right foot 17%, left knee 17%. A descriptive same-site 7-day-gap rule gives 84 episodes. These are self-reported complaints, not time-loss injuries.
- Illness: 2 reports. Too sparse to fit; illness is an assumption.
- Game performance: 26 reports from 4 athletes over 21 dates. SoccerMon cannot supply a fixture calendar.

## Caribou DK1 (fit 2020–2023; holdout 2024 in brackets)

**Fixture calendar:** 48 club-seasons, 27 matches per club-season median (range 23–41) [26.5]. Rest days median 6 [7]; minimum 3; 18.1% of gaps ≤ 3 days [18.0%]; no same-day doubles. Longest in-season gap median 72 days (winter break). 28-day windows: median 3 matches, maximum 9. Competition mix: league 76%, domestic cup 14%, other 7%, international 3%.

**Match roles** (lineup-listed rows): starter 57.3%, used substitute 21.2%, unused substitute 21.5% [54.6 / 21.9 / 23.4]. Starters complete 90 min in 59.5% [59.0%]: goalkeepers 96%, defenders 72%, midfielders 52%, attackers 34%. Used substitutes play median 18 min (p95 45).

**Squad dynamics:** 34 listed players per club-season (median); 11 players start at least half the club's matches. Start-share distribution is highly skewed (median 0.21, p75 0.57). Consecutive-start runs median 2, p95 10. 18.1% of matches inside a player's span are unlisted. Caribou cannot separate injury, illness, selection or transfer for those.

**Profiles (men's reference, 883 players):** position defender 34%, attacker 30%, midfielder 26%, goalkeeper 11%; foot right 65%, left 23%, both 6%, missing 6%; age at first reference season median 22.1 (p5 17.3, p95 31.0). Heights are men's and not transferred.

**Integrity notes:** 652 starter lineup rows have no appearance minutes (excluded from minute fits, kept as role evidence); 12 duplicate lineup rows dropped; 1 appearance without a lineup row.

## Implications for the generator

1. Wellness can be fitted credibly from SM (marginals, player effects, autocorrelation, correlations, reporting process, load response).
2. Fixtures, starts and minutes come from DK1 templates. Their application to a women's cohort is an assumption (A2).
3. No permitted injury-history source exists. Injury onset and duration are configurable assumptions (A3–A4), tested under a null-effect scenario. Any injury-model metric is synthetic-only and reflects these assumptions.
4. Illness is an assumption (A5). Self-rated game performance is display-only.
