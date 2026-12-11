"""Model-ready player-day panel and separate labels for ANY dataset in the canonical format
(synthetic runs from synth.generate, or club data converted by synth.ingest).

- the 52 readiness features via ml.feature_engineering.feature_calendar (date-only cutoff: records dated < t).
- the readiness_decline_3d label via ml.endpoints.build_labels.
- 2.0 match-exposure and injury-history features from exported tables only, never generator internals.
- Personal histories reset at the dataset's season start month (dataset_protocol.json), not at 1 January.

Run: python -m synth.features --run season_2025_26   (a folder name under data/synthetic/ or a path)
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ml.common import save_json
from ml.endpoints import build_labels
from ml.feature_engineering import feature_calendar, FEATURES as READINESS_FEATURES
from synth.common import SYNTHETIC, assert_not_source_data


def dataset_dir(name_or_path):
    p = Path(name_or_path)
    return p if p.is_absolute() or (p.exists() and p.is_dir() and len(p.parts) > 1) else SYNTHETIC / str(name_or_path)


def load_protocol(d):
    f = Path(d) / 'dataset_protocol.json'
    return json.loads(f.read_text()) if f.exists() else {'season_start_month': 1}


def season_id(dates, start_month):
    """Season label = calendar year in which the season started (start_month=1 gives calendar-year seasons)."""
    dates = pd.to_datetime(dates)
    return (dates.dt.year - (dates.dt.month < start_month).astype(int)) if isinstance(dates, pd.Series) else dates.year - int(dates.month < start_month)


def asof_readiness_features(cal, athlete_id, as_of, start_month):
    """Online twin of ml.feature_engineering.build_features_as_of, but resetting at the dataset season (cal.season)
    instead of the calendar year. Same past-only rule: rows dated < t and available by t, plus an empty cutoff row."""
    t = pd.Timestamp(as_of).tz_localize(None).normalize()
    season = season_id(t, start_month)
    g = cal[(cal.athlete_id == athlete_id) & (cal.report_date < t) & (cal.season == season)].copy()
    if 'available_at' in g:
        g = g[g.available_at.isna() | (g.available_at <= t)]
    row = {c: np.nan for c in ['readiness', 'fatigue_burden', 'sleep_quality', 'sleep_duration_hours', 'load']}
    row.update(athlete_id=athlete_id, team_id=athlete_id.split('-')[0], season=season, report_date=t)
    g = pd.concat([g, pd.DataFrame([row])], ignore_index=True)
    return feature_calendar(g).iloc[-1]

MATCH_FEATURES = ['minutes_last_7d', 'minutes_last_14d', 'minutes_last_28d', 'matches_last_7d', 'matches_last_14d', 'matches_last_28d',
                  'full_matches_last_14d', 'consecutive_starts', 'match_minutes_ewma', 'match_load_ratio', 'days_since_last_match',
                  'team_fixtures_last_7d', 'short_rest_matches_14d']
INJURY_FEATURES = ['prior_injury_count', 'injuries_last_90d', 'injuries_last_365d', 'days_since_last_injury', 'days_since_return',
                   'recent_return_flag', 'previous_completed_injury_duration', 'prior_days_missed']
EXTRA_FEATURES = MATCH_FEATURES + INJURY_FEATURES + ['age', 'wellness_missing_rate_7d']
QUALITY = ['observed_days_7d', 'history_length_days', 'missing_feature_count', 'data_quality_flag']


def load_run(run):
    d = dataset_dir(run)
    return {n: pd.read_parquet(d / f'{n}.parquet') for n in ['players', 'fixtures', 'appearances', 'wellness_daily', 'injury_events']}


def wellness_calendar(wellness, start_month=1):
    c = wellness.rename(columns={'player_id': 'athlete_id', 'date': 'report_date'})[
        ['athlete_id', 'team_id', 'report_date', 'readiness', 'fatigue_burden', 'sleep_quality', 'sleep_duration_hours', 'load', 'session_count']].copy()
    c['season'] = season_id(c.report_date, start_month)
    c['available_at'] = c.report_date + pd.Timedelta(days=1)
    c['wellness_observed'] = c.readiness.notna()
    return c


def past_rolling(s, w, how='sum'):
    p = s.shift(1)
    return getattr(p.rolling(w, min_periods=1), how)()


def match_features(t, players, fixtures, apps):
    """t: DataFrame of (player_id, date) for the full grid, sorted."""
    mins = apps.groupby(['player_id', 'match_date']).minutes_played.sum()
    out = []
    for pid, g in t.groupby('player_id', sort=False):
        idx = g.date
        m = mins.get(pid, pd.Series(dtype=float)).reindex(idx, fill_value=0).astype(float)
        m.index = idx
        played = (m > 0).astype(float); full = (m >= 90).astype(float)
        f = pd.DataFrame(index=idx)
        for w in [7, 14, 28]:
            f[f'minutes_last_{w}d'] = past_rolling(m, w)
            f[f'matches_last_{w}d'] = past_rolling(played, w)
        f['full_matches_last_14d'] = past_rolling(full, 14)
        f['match_minutes_ewma'] = m.shift(1).ewm(span=7, adjust=False).mean()
        mean7, mean28 = m.shift(1).rolling(7, min_periods=7).mean(), m.shift(1).rolling(28, min_periods=28).mean()
        f['match_load_ratio'] = mean7 / mean28.where(mean28 > 0)
        last = pd.Series(np.where(played > 0, np.arange(len(idx)), np.nan), index=idx).shift(1).ffill()
        f['days_since_last_match'] = np.arange(len(idx)) - last.to_numpy()
        gap = pd.Series(np.arange(len(idx)), index=idx)[played > 0].diff()
        short = pd.Series(0.0, index=idx); short.loc[gap[gap <= 3].index] = 1.0
        f['short_rest_matches_14d'] = past_rolling(short, 14)
        team = players.loc[players.player_id == pid, 'team_id'].iloc[0]
        tf = pd.Series(1.0, index=fixtures.loc[fixtures.team_id == team, 'match_date']).groupby(level=0).sum().reindex(idx, fill_value=0)
        f['team_fixtures_last_7d'] = past_rolling(tf, 7)
        a = apps[(apps.player_id == pid) & apps.match_role.ne('unavailable')].sort_values('match_date')
        streak, run = [], 0
        for s in a.starter:
            run = run + 1 if s else 0; streak.append(run)
        cs = pd.Series(streak, index=a.match_date, dtype=float).groupby(level=0).last()
        f['consecutive_starts'] = cs.reindex(idx).shift(1).ffill().fillna(0).to_numpy()
        f['player_id'] = pid; f['date'] = idx.to_numpy()
        out.append(f.reset_index(drop=True))
    return pd.concat(out, ignore_index=True)


def injury_features(t, injuries):
    out = []
    for pid, g in t.groupby('player_id', sort=False):
        dates = g.date.to_numpy()
        inj = injuries[injuries.player_id == pid]
        on = inj.injury_onset_date.to_numpy(); ret = inj.return_date.to_numpy(); dm = inj.days_missed.to_numpy()
        day = np.timedelta64(1, 'D')
        f = {'player_id': pid, 'date': dates}
        if len(inj) == 0:
            f.update(prior_injury_count=0.0, injuries_last_90d=0.0, injuries_last_365d=0.0, days_since_last_injury=np.nan, days_since_return=np.nan,
                     recent_return_flag=0.0, previous_completed_injury_duration=np.nan, prior_days_missed=0.0)
            out.append(pd.DataFrame(f)); continue
        known = on[None, :] < dates[:, None]                        # onset strictly before t
        completed = ret[None, :] < dates[:, None]                   # returned strictly before t
        age_on = (dates[:, None] - on[None, :]) / day
        f['prior_injury_count'] = known.sum(1).astype(float)
        f['injuries_last_90d'] = (known & (age_on <= 90)).sum(1).astype(float)
        f['injuries_last_365d'] = (known & (age_on <= 365)).sum(1).astype(float)
        f['days_since_last_injury'] = np.where(known.any(1), np.where(known, age_on, np.inf).min(1), np.nan)
        since_ret = np.where(completed, (dates[:, None] - ret[None, :]) / day, np.inf).min(1)
        f['days_since_return'] = np.where(completed.any(1), since_ret, np.nan)
        f['recent_return_flag'] = (f['days_since_return'] <= 28).astype(float)
        last_completed = np.where(completed, ret[None, :].astype('datetime64[D]').astype(np.int64), -1).argmax(1)
        f['previous_completed_injury_duration'] = np.where(completed.any(1), dm[last_completed], np.nan).astype(float)
        f['prior_days_missed'] = np.where(completed, dm[None, :], 0).sum(1).astype(float)
        out.append(pd.DataFrame(f))
    return pd.concat(out, ignore_index=True)


def injury_labels(t, wellness, injuries, horizon=7):
    last = wellness.date.max()
    status = wellness.set_index(['player_id', 'date']).availability_status
    lab = t[['player_id', 'date']].copy()
    onset = injuries.groupby(['player_id', 'injury_onset_date']).size().rename('n')
    pos = np.zeros(len(lab), bool)
    for k in range(1, horizon + 1):
        key = pd.MultiIndex.from_arrays([lab.player_id, lab.date + pd.Timedelta(days=k)])
        pos |= onset.reindex(key).notna().to_numpy()
    avail = status.reindex(pd.MultiIndex.from_arrays([lab.player_id, lab.date])).eq('available').to_numpy()
    truncated = (lab.date + pd.Timedelta(days=horizon) > last).to_numpy()
    lab['new_injury_onset_7d'] = np.where(~avail | truncated, np.nan, pos.astype(float))
    lab['unavailable_at_t'] = ~avail
    return lab


def player_features_as_of(tables, player_id, as_of):
    """Online as-of builder for one player (scenario editor). Same code paths as the batch panel; uses only records dated < as_of."""
    t = pd.Timestamp(as_of).normalize()
    pl = tables['players'][tables['players'].player_id == player_id]
    if pl.empty:
        raise KeyError(player_id)
    team = pl.team_id.iloc[0]
    w = tables['wellness_daily'][(tables['wellness_daily'].player_id == player_id) & (tables['wellness_daily'].date <= t)]
    first = w.date.min()
    ssm = tables.get('season_start_month', 1)
    base_row = asof_readiness_features(wellness_calendar(w[w.date < t], ssm), player_id, t, ssm)
    grid = pd.DataFrame({'player_id': player_id, 'date': pd.date_range(first, t, freq='D')})
    apps = tables['appearances'][(tables['appearances'].player_id == player_id) & (tables['appearances'].match_date < t)]
    fx = tables['fixtures'][(tables['fixtures'].team_id == team) & (tables['fixtures'].match_date < t)]
    inj = tables['injury_events'][(tables['injury_events'].player_id == player_id) & (tables['injury_events'].injury_onset_date < t)]
    mf = match_features(grid, pl, fx, apps).iloc[-1]
    jf = injury_features(grid, inj).iloc[-1]
    row = base_row.drop(labels=['athlete_id', 'team_id', 'as_of'], errors='ignore').to_dict()
    row.update({k: mf[k] for k in MATCH_FEATURES}); row.update({k: jf[k] for k in INJURY_FEATURES})
    row['age'] = (t - pl.date_of_birth.iloc[0]).days / 365.25
    row['wellness_missing_rate_7d'] = 1 - row['readiness_count_7d'] / 7
    row['history_length_days'] = (t - first).days
    row.update(player_id=player_id, team_id=team, date=t, position=pl.position.iloc[0])
    return pd.Series(row)


def build(run):
    d = dataset_dir(run)
    t = load_run(d)
    ssm = load_protocol(d).get('season_start_month', 1)
    players, wellness = t['players'], t['wellness_daily']
    synthetic = bool(wellness['is_synthetic'].all()) if 'is_synthetic' in wellness else False
    cal = wellness_calendar(wellness, ssm)
    feats = feature_calendar(cal)
    readiness_labels = build_labels(cal, feats)
    feats = feats.drop(columns=['team_id']).rename(columns={'athlete_id': 'player_id', 'as_of': 'date'})
    grid = wellness[['player_id', 'team_id', 'date', 'is_warmup']].sort_values(['player_id', 'date']).reset_index(drop=True)
    panel = grid.merge(feats, on=['player_id', 'date'], how='left', validate='one_to_one')
    panel = panel.merge(match_features(grid, players, t['fixtures'], t['appearances']), on=['player_id', 'date'], validate='one_to_one')
    panel = panel.merge(injury_features(grid, t['injury_events']), on=['player_id', 'date'], validate='one_to_one')
    panel = panel.merge(players[['player_id', 'position', 'date_of_birth']], on='player_id')
    panel['age'] = (panel.date - panel.date_of_birth).dt.days / 365.25
    panel = panel.drop(columns='date_of_birth')
    panel['wellness_missing_rate_7d'] = 1 - panel.readiness_count_7d / 7
    panel['observed_days_7d'] = panel.readiness_count_7d
    panel['history_length_days'] = (panel.date - panel.groupby('player_id').date.transform('min')).dt.days
    panel['missing_feature_count'] = panel[READINESS_FEATURES + EXTRA_FEATURES].isna().sum(1)
    reasons = pd.DataFrame({'insufficient_history': panel.readiness_count_28d.fillna(0) < 14, 'low_reporting_adherence': panel.readiness_count_7d.fillna(0) < 5,
                            'stale_or_missing_report': ~(panel.readiness_age <= 2), 'baseline_variance_unavailable': ~(panel.readiness_std_28d > 0)})
    panel['data_quality_flag'] = reasons.apply(lambda r: ';'.join(r.index[r.to_numpy()]), axis=1).replace('', 'ok')
    panel['is_synthetic'] = synthetic
    labels = readiness_labels.rename(columns={'athlete_id': 'player_id', 'as_of': 'date', 'label': 'readiness_decline_3d'})
    labels = grid[['player_id', 'team_id', 'date']].merge(labels, on=['player_id', 'date'], how='left', validate='one_to_one')
    labels = labels.merge(injury_labels(grid, wellness, t['injury_events']), on=['player_id', 'date'], validate='one_to_one')
    labels['label_available_readiness'] = labels.readiness_decline_3d.notna()
    labels['label_available_injury'] = labels.new_injury_onset_7d.notna()
    labels['is_synthetic'] = synthetic
    out = assert_not_source_data(d)
    panel.to_parquet(out / 'player_day_features.parquet', index=False)
    labels.to_parquet(out / 'labels.parquet', index=False)
    summary = {'rows': len(panel), 'v1_eligible_rows': int(panel.eligible.sum()),
               'readiness_label_available': int(labels.label_available_readiness.sum()), 'readiness_prevalence': float(labels.readiness_decline_3d.mean()),
               'injury_label_available': int(labels.label_available_injury.sum()), 'injury_prevalence': float(labels.new_injury_onset_7d.mean())}
    save_json(out / 'features_summary.json', summary)
    return summary


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', default='season_2025_26'); a = ap.parse_args()
    print(json.dumps(build(a.run), indent=1))


if __name__ == '__main__':
    main()
