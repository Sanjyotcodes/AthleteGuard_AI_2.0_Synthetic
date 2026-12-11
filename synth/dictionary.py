"""Frozen 2.0 synthetic data dictionary: single source of truth for schema, provenance and model eligibility.

Provenance tags: SM SoccerMon | CA Caribou (dcaribou) | TI salimt injuries (BLOCKED: no licence) |
DERIVED computed from generated history | ASSUMPTION simulated link/rule not established by paired evidence |
IDENTITY entirely fictional. A tag means inspiration for the generator, never a real measurement.
Every exported synthetic row carries is_synthetic=true.

Run: python -m synth.dictionary  -> data/synthetic/feature_dictionary.csv
"""
import csv

from ml.feature_engineering import FEATURES as READINESS_FEATURES
from synth.common import SYNTHETIC, assert_not_source_data

COLUMNS = ['field', 'table', 'dtype', 'unit', 'domain', 'availability', 'provenance', 'method', 'model_role', 'limitations']
# model_role: feature | label | key | display | metadata | generator_internal (never exported to models or API)

E = []


def add(field, table, dtype, unit, domain, availability, provenance, method, model_role, limitations=''):
    E.append(dict(zip(COLUMNS, [field, table, dtype, unit, domain, availability, provenance, method, model_role, limitations])))


# ---- players (one row per fictional player)
add('player_id', 'players', 'string', '', 'AG-SYN-000001..', 'static', 'IDENTITY', 'Sequential fictional ID', 'key', 'Not a predictor; never parse team from it')
add('player_name', 'players', 'string', '', 'invented', 'static', 'IDENTITY', 'Sampled from fictional given/family name lists independent of any source', 'display', 'Not a predictor; any resemblance to a real person is coincidental')
add('team_id', 'players', 'string', '', 'AG-SYN-T01..', 'static', 'IDENTITY', 'Explicit column', 'key', 'Not a predictor')
add('team_name', 'players', 'string', '', 'invented', 'static', 'IDENTITY', 'Fictional club names', 'display', '')
add('is_synthetic', 'all', 'bool', '', 'true', 'static', 'IDENTITY', 'Constant', 'metadata', 'Must be true on every exported row')
add('date_of_birth', 'players', 'date', '', 'age 17-36 at season start', 'static', 'ASSUMPTION', "Age shape from CA DK1 men's reference, configurable for women's cohort", 'generator_internal', "No women's age source in permitted data")
add('age', 'player_day_features', 'float', 'years', '15-40', 'as of date t', 'DERIVED', '(t - date_of_birth)/365.25', 'feature', 'Assumed distribution; synthetic-only experiments')
add('height_cm', 'players', 'float', 'cm', '150-190', 'static', 'ASSUMPTION', "Configured women's distribution; CA heights are men's and not transferred", 'display', 'Display only; not a model input')
add('position', 'players', 'category', '', 'Goalkeeper|Defender|Midfield|Attack', 'static', 'CA', 'Squad composition from CA DK1 position proportions', 'feature', "Men's league proportions")
add('sub_position', 'players', 'category', '', 'CA sub-positions', 'static', 'CA', 'Conditional on position', 'display', '')
add('preferred_foot', 'players', 'category', '', 'right|left|both', 'static', 'CA', 'Conditional on position', 'display', '')
add('baseline_*', 'latent_players', 'float', 'scale units', '', 'static', 'SM', 'Player random effects (wellness means, within-SD, reporting propensity, load tolerance)', 'generator_internal', 'Never exported to models or API')

# ---- fixtures / appearances
add('fixture_id', 'fixtures', 'string', '', 'AG-SYN-F######', 'scheduled', 'IDENTITY', 'Fictional fixture', 'key', '')
add('match_date', 'fixtures', 'date', '', 'season window', 'scheduled', 'CA', 'Team calendar sampled from DK1 rest-day / congestion templates; one fixture per team per day max', 'key', "Men's schedule density applied to women's cohort (ASSUMPTION)")
add('competition_type', 'fixtures', 'category', '', 'league|cup|other', 'scheduled', 'CA', 'DK1 competition mix', 'display', '')
add('match_role', 'appearances', 'category', '', 'starter|sub_used|unused_sub|not_selected|unavailable', 'after match', 'CA', 'Conditional on availability, position and player start propensity', 'generator_internal', 'unavailable only from simulated injury/illness')
add('starter', 'appearances', 'bool', '', '', 'after match', 'DERIVED', 'match_role == starter', 'generator_internal', 'Lineup-supported pattern from CA lineups')
add('minutes_played', 'appearances', 'int', 'min', '0-120', 'after match', 'CA', 'Role- and position-conditional empirical minutes', 'generator_internal', 'Exposure proxy, not physiological load')
for f, d in [('goals', 'per90 by position'), ('assists', 'per90 by position'), ('yellow_cards', 'per90 by position'), ('red_cards', 'per90 by position')]:
    add(f, 'appearances', 'int', 'count', '>=0', 'after match', 'CA', f'Poisson on minutes using CA {d} rates', 'display', 'Display only')

# ---- training sessions
add('session_id', 'training_sessions', 'string', '', '', 'end of day', 'IDENTITY', '', 'key', '')
add('session_type', 'training_sessions', 'category', '', 'training|match', 'end of day', 'ASSUMPTION', 'Match days carry one match session; no extra training sRPE double-counted', 'generator_internal', 'SoccerMon does not label match sessions')
add('duration_min', 'training_sessions', 'int', 'min', '0-180', 'end of day', 'SM', 'Empirical duration conditional on weekday/session type', 'generator_internal', '')
add('rpe', 'training_sessions', 'int', 'CR-10', '0-10', 'end of day', 'SM', 'Empirical RPE, correlated with duration (SM r~0.40)', 'generator_internal', '')
add('srpe', 'training_sessions', 'float', 'AU', '>=0', 'end of day', 'DERIVED', 'rpe * duration_min', 'generator_internal', '')
add('load', 'wellness_daily', 'float', 'AU', '>=0 or null', 'next morning', 'DERIVED', 'Sum of day srpe; null when no session record (rest vs missing ambiguous)', 'generator_internal', 'Input to load features')
add('session_count', 'wellness_daily', 'int', 'count', '0-3 or null', 'next morning', 'DERIVED', 'Sessions recorded that day', 'generator_internal', '')
add('rest_day_flag', 'wellness_daily', 'bool', '', '', 'scheduled', 'ASSUMPTION', 'Known scheduled rest (generator truth); exported only as display', 'display', 'Models cannot distinguish rest from missing; not a model input')

# ---- daily wellness (source orientation preserved)
add('wellness_report_present', 'wellness_daily', 'bool', '', '', 'next morning', 'SM', 'Two-state Markov reporting with player propensity (SM P(r|r)=0.88, P(r|miss)=0.32)', 'generator_internal', '')
add('readiness', 'wellness_daily', 'int', 'scale', '1-10', 'next morning', 'SM', 'Latent AR state + player effect + load response, discretised', 'generator_internal', 'Self-reported proxy')
add('fatigue', 'wellness_daily', 'int', 'scale', '1-5 (higher = fresher, source orientation)', 'next morning', 'SM', 'Correlated latent component', 'generator_internal', 'Models use fatigue_burden = 6 - fatigue')
add('fatigue_burden', 'wellness_daily', 'int', 'scale', '1-5 (higher = more fatigue)', 'next morning', 'DERIVED', '6 - fatigue', 'generator_internal', '')
add('sleep_quality', 'wellness_daily', 'int', 'scale', '1-5', 'next morning', 'SM', 'Correlated latent component', 'generator_internal', '')
add('sleep_duration_hours', 'wellness_daily', 'float', 'h', '0-24 (SM observed 1-12, half-hour grid)', 'next morning', 'SM', 'Player mean + noise, snapped to SM grid', 'generator_internal', 'Hours, not minutes')
for f in ['soreness', 'stress', 'mood']:
    add(f, 'wellness_daily', 'int', 'scale', '1-5 (source orientation; evidence suggests higher = better)', 'next morning', 'SM', 'Correlated latent component', 'generator_internal', 'Direction unverified; excluded from model inputs')
add('injury_report_present', 'wellness_daily', 'bool', '', '', 'next morning', 'SM', 'Self-reported complaint process; persists across days per SM repetition pattern', 'generator_internal', 'Not a time-loss injury')
add('self_reported_injury_location', 'wellness_daily', 'category', '', 'SM body sites', 'next morning', 'SM', 'SM site proportions', 'display', '')
add('self_reported_injury_severity', 'wellness_daily', 'category', '', 'minor|major', 'next morning', 'SM', 'SM severity proportions', 'display', '')
add('illness_report_present', 'wellness_daily', 'bool', '', '', 'next morning', 'ASSUMPTION', 'Configured illness rate (SM TeamA 2020 has only 2 reports)', 'display', 'Rate is an assumption')
add('illness_symptoms', 'wellness_daily', 'string', '', 'free list', 'next morning', 'ASSUMPTION', 'Small symptom vocabulary', 'display', '')
for f in ['team_performance_rating', 'offensive_performance_rating', 'defensive_performance_rating']:
    add(f, 'appearances', 'int', 'scale', '1-10', 'after match', 'SM', 'NOT GENERATED in syn-0.1.0 (A11): only 26 SM reports in the fit partition', 'display', 'Thin evidence; reserved field')
add('illness_event_id', 'illness_events', 'string', '', 'AG-SYN-L######', 'onset', 'IDENTITY', '', 'key', '')
add('illness_onset_date', 'illness_events', 'date', '', '', 'onset', 'ASSUMPTION', 'Daily hazard from A5 episodes per player-season', 'generator_internal', 'SM fit partition has 2 illness reports')
add('days_ill', 'illness_events', 'int', 'days', '>=1', 'recovery (future)', 'ASSUMPTION', 'Log-normal duration (A5)', 'generator_internal', 'Hidden while ongoing in the API')
add('symptoms', 'illness_events', 'string', '', 'small vocabulary', 'onset', 'ASSUMPTION', 'Random 1-2 symptoms', 'display', '')
add('logged', 'training_sessions', 'bool', '', '', 'end of day', 'ASSUMPTION', 'Player session-logging propensity from SM per-athlete session-day rates (A8)', 'generator_internal', 'Unlogged sessions add true load but are missing in exported load')
add('severity', 'injury_events', 'category', '', 'minor|major', 'onset', 'SM', 'SM self-reported severity mix (minor 73% / major 27%)', 'display', 'Self-report severity mapped onto assumed time-loss durations')
add('censored_at_end', 'injury_events', 'bool', '', '', 'offline', 'DERIVED', 'Episode extends beyond the simulated timeline', 'metadata', '')
add('is_warmup', 'wellness_daily', 'bool', '', '', 'static', 'DERIVED', 'First warm-up days of the timeline; excluded from experiments', 'metadata', '')

# ---- injury / availability (TI blocked => assumption)
add('injury_event_id', 'injury_events', 'string', '', '', 'onset', 'IDENTITY', '', 'key', '')
add('injury_onset_date', 'injury_events', 'date', '', '', 'onset (future relative to features)', 'ASSUMPTION', 'Discrete-time hazard: configurable base rate x exposure/load/history multipliers', 'label', 'TI unavailable; hazard is assumed, not a validated injury predictor')
add('injury_body_area', 'injury_events', 'category', '', 'knee|foot_ankle|leg|thigh|hip_groin|trunk|head_neck', 'onset', 'ASSUMPTION', 'SM self-reported site proportions mapped to areas', 'display', 'Complaint sites are not clinical diagnoses')
add('days_missed', 'injury_events', 'int', 'days', '>=1', 'return (future)', 'ASSUMPTION', 'Configured log-normal duration by severity', 'generator_internal', 'Never a feature for the onset day')
add('return_date', 'injury_events', 'date', '', '', 'return (future)', 'DERIVED', 'onset + days_missed', 'generator_internal', 'Never a feature before it happens')
add('games_missed', 'injury_events', 'int', 'count', '>=0', 'return (future)', 'DERIVED', 'Team fixtures inside absence', 'generator_internal', '')
add('availability_status', 'wellness_daily', 'category', '', 'available|injured|ill', 'start of day', 'DERIVED', 'From events active on that day', 'generator_internal', 'Active injury rows are excluded from onset negatives')

# ---- model-ready panel: readiness features (ml.feature_engineering)
for f in READINESS_FEATURES:
    add(f, 'player_day_features', 'float', '', 'see ml/feature_engineering.py', 'records dated < t (date-only cutoff)', 'DERIVED', 'ml.feature_engineering.feature_calendar', 'feature', 'Computed after simulation; never generated directly')

# ---- 2.0 additional features (computed after simulation, records dated < t)
for f, m in [('minutes_last_7d', 'sum'), ('minutes_last_14d', 'sum'), ('minutes_last_28d', 'sum'), ('matches_last_7d', 'count'), ('matches_last_14d', 'count'),
             ('matches_last_28d', 'count'), ('full_matches_last_14d', 'count minutes>=90'), ('consecutive_starts', 'run length up to t-1'),
             ('match_minutes_ewma', 'EWMA span 7 of daily minutes'), ('match_load_ratio', '7d mean / 28d mean daily minutes (coupled, documented); null if denominator 0'),
             ('days_since_last_match', 'calendar days'), ('team_fixtures_last_7d', 'team fixtures count'), ('short_rest_matches_14d', 'matches with <=3 days since previous')]:
    add(f, 'player_day_features', 'float', 'min or count', '>=0', 'records dated < t', 'DERIVED', m, 'feature', 'Exposure proxy from CA-informed schedule')
for f, m in [('prior_injury_count', 'completed onsets before t'), ('injuries_last_90d', 'onsets in t-90..t-1'), ('injuries_last_365d', 'onsets in t-365..t-1'),
             ('days_since_last_injury', 'since last onset'), ('days_since_return', 'since last return <= t-1'), ('recent_return_flag', 'return within 28d'),
             ('previous_completed_injury_duration', 'days of last completed episode'), ('prior_days_missed', 'sum over completed episodes')]:
    add(f, 'player_day_features', 'float', 'count or days', '>=0 or null', 'known by t', 'DERIVED', m, 'feature', 'Only completed/known past episodes')
add('wellness_missing_rate_7d', 'player_day_features', 'float', 'share', '0-1', 'records dated < t', 'DERIVED', '1 - reports/7 over t-7..t-1', 'feature', '')

# ---- labels (separate table; never joined into inference matrices)
add('readiness_decline_3d', 'labels', 'float', '', '1|0|null', 'future t+1..t+3', 'DERIVED', 'ml.endpoints.build_labels', 'label', 'Synthetic-only metric')
add('new_injury_onset_7d', 'labels', 'float', '', '1|0|null', 'future t+1..t+7', 'DERIVED', 'Onset in t+1..t+7; null if injured/ill at t or horizon truncated', 'label', 'Assumed hazard; not clinical validation')
add('label_available', 'labels', 'bool', '', '', 'offline only', 'DERIVED', 'Label not null', 'label', '')

# ---- quality / metadata
for f, m in [('observed_days_7d', 'wellness reports t-7..t-1'), ('history_length_days', 'days since first record'), ('missing_feature_count', 'nulls in feature row'), ('data_quality_flag', 'readiness quality gate reasons')]:
    add(f, 'player_day_features', 'int|string', '', '', 'records dated < t', 'DERIVED', m, 'metadata', '')
for f in ['generation_version', 'scenario_id', 'seed']:
    add(f, 'all', 'string', '', '', 'static', 'ASSUMPTION', 'Generator metadata', 'metadata', 'Never a model input')


def write():
    fields = [e['field'] for e in E]
    dup = {f for f in fields if fields.count(f) > 1}
    if dup:
        raise ValueError(f'duplicate dictionary fields: {sorted(dup)}')
    out = assert_not_source_data(SYNTHETIC / 'feature_dictionary.csv')
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader(); w.writerows(E)
    return out


if __name__ == '__main__':
    path = write()
    roles = {}
    for e in E:
        roles[e['model_role']] = roles.get(e['model_role'], 0) + 1
    print(path.name, len(E), 'fields', roles)
