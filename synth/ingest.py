"""Bring-your-own-data: validate a folder of club CSV files and convert it to the canonical dataset format.

The website, feature builder and model training work on the canonical format only, so a club dataset that passes
this validator runs through exactly the same pipeline as the synthetic demo:

    python -m synth.ingest --source path/to/club_csvs --out data/datasets/<club_season>
    python -m synth.features --run data/datasets/<club_season>
    python -m synth.train_bundle --run data/datasets/<club_season>
    $env:ATHLETEGUARD_DATASET_DIR = "data/datasets/<club_season>"; python scripts/start.py

The CSV contract is documented in docs/DATA_CONTRACT.md (header-only templates in data/templates/).
    python -m synth.ingest --export-from season_2025_26 --to <folder> [--players N --days N]   writes the contract format.
"""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from ml.common import save_json
from synth.common import assert_not_source_data
from synth.features import dataset_dir

WELLNESS = ['readiness', 'fatigue', 'sleep_quality', 'sleep_duration_hours', 'soreness', 'stress', 'mood']
RANGES = {'readiness': (1, 10), 'fatigue': (1, 5), 'sleep_quality': (1, 5), 'sleep_duration_hours': (0, 24), 'soreness': (1, 5), 'stress': (1, 5), 'mood': (1, 5),
          'rpe': (0, 10), 'duration_min': (0, 300), 'minutes_played': (0, 130)}
CONTRACT = {
    'players.csv': {'required': ['player_id', 'player_name', 'team_id', 'team_name', 'position'],
                    'optional': ['sub_position', 'date_of_birth', 'preferred_foot', 'height_cm', 'shirt_number']},
    'wellness.csv': {'required': ['player_id', 'date', 'readiness'], 'optional': [w for w in WELLNESS if w != 'readiness']},
    'training_sessions.csv': {'required': ['player_id', 'date', 'duration_min', 'rpe'], 'optional': ['session_type']},
    'fixtures.csv': {'required': ['fixture_id', 'team_id', 'match_date'], 'optional': ['competition_type', 'opponent', 'home']},
    'appearances.csv': {'required': ['fixture_id', 'player_id', 'minutes_played'], 'optional': ['match_role', 'goals', 'assists', 'yellow_cards', 'red_cards']},
    'injuries.csv': {'required': ['player_id', 'injury_onset_date'], 'optional': ['return_date', 'injury_body_area', 'severity']},
    'illnesses.csv': {'required': ['player_id', 'illness_onset_date', 'days_ill'], 'optional': ['symptoms'], 'file_optional': True},
}
POSITIONS = {'Goalkeeper', 'Defender', 'Midfield', 'Attack'}
WARMUP_DAYS = 28


class ContractError(ValueError):
    pass


def read(source, name, errors):
    spec = CONTRACT[name]; f = Path(source) / name
    if not f.exists():
        if spec.get('file_optional'):
            return pd.DataFrame(columns=spec['required'] + spec['optional'])
        errors.append(f'{name}: file missing'); return None
    df = pd.read_csv(f)
    missing = [c for c in spec['required'] if c not in df]
    if missing:
        errors.append(f'{name}: missing required columns {missing}')
    for c in spec['optional']:
        if c not in df:
            df[c] = np.nan
    return df


def to_date(df, col, name, errors, allow_blank=False):
    parsed = pd.to_datetime(df[col], format='%Y-%m-%d', errors='coerce')
    bad = parsed.isna() & (df[col].notna() if allow_blank else True)
    if bad.any():
        errors.append(f'{name}: {int(bad.sum())} rows with invalid {col} (expected YYYY-MM-DD), e.g. row {int(np.flatnonzero(bad)[0]) + 2}')
    df[col] = parsed


def check_range(df, col, name, errors):
    lo, hi = RANGES[col]; v = pd.to_numeric(df[col], errors='coerce')
    bad = df[col].notna() & (v.isna() | (v < lo) | (v > hi))
    if bad.any():
        errors.append(f'{name}: {int(bad.sum())} rows with {col} outside {lo}-{hi}, e.g. row {int(np.flatnonzero(bad)[0]) + 2}')
    df[col] = v


def ingest(source, out, protocol_path=None):
    errors = []
    t = {n: read(source, n, errors) for n in CONTRACT}
    if errors:
        raise ContractError('\n'.join(errors))
    pl, w, s, fx, ap, inj, ill = (t[k] for k in ['players.csv', 'wellness.csv', 'training_sessions.csv', 'fixtures.csv', 'appearances.csv', 'injuries.csv', 'illnesses.csv'])
    if pl.player_id.duplicated().any(): errors.append('players.csv: duplicate player_id')
    bad_pos = ~pl.position.isin(POSITIONS)
    if bad_pos.any(): errors.append(f'players.csv: position must be one of {sorted(POSITIONS)} ({int(bad_pos.sum())} rows)')
    to_date(pl, 'date_of_birth', 'players.csv', errors, allow_blank=True)
    for df, col, name in [(w, 'date', 'wellness.csv'), (s, 'date', 'training_sessions.csv'), (fx, 'match_date', 'fixtures.csv'), (inj, 'injury_onset_date', 'injuries.csv'), (ill, 'illness_onset_date', 'illnesses.csv')]:
        if len(df): to_date(df, col, name, errors)
    if len(inj): to_date(inj, 'return_date', 'injuries.csv', errors, allow_blank=True)
    for c in WELLNESS: check_range(w, c, 'wellness.csv', errors)
    for c in ['rpe', 'duration_min']: check_range(s, c, 'training_sessions.csv', errors)
    check_range(ap, 'minutes_played', 'appearances.csv', errors)
    ids = set(pl.player_id)
    for df, name in [(w, 'wellness.csv'), (s, 'training_sessions.csv'), (ap, 'appearances.csv'), (inj, 'injuries.csv'), (ill, 'illnesses.csv')]:
        unknown = ~df.player_id.isin(ids)
        if unknown.any(): errors.append(f'{name}: {int(unknown.sum())} rows reference player_id not in players.csv')
    if w.duplicated(['player_id', 'date']).any(): errors.append('wellness.csv: more than one report for the same player and date')
    if fx.fixture_id.duplicated().any() and fx.duplicated(['fixture_id', 'team_id']).any(): errors.append('fixtures.csv: duplicate fixture_id/team_id')
    if fx.duplicated(['team_id', 'match_date']).any(): errors.append('fixtures.csv: a team has two fixtures on the same date')
    if (~ap.fixture_id.isin(fx.fixture_id)).any(): errors.append('appearances.csv: fixture_id not found in fixtures.csv')
    if len(inj) and ((inj.return_date.notna()) & (inj.return_date <= inj.injury_onset_date)).any(): errors.append('injuries.csv: return_date must be after injury_onset_date')
    if errors:
        raise ContractError('\n'.join(errors))

    proto = json.loads(Path(protocol_path or Path(source) / 'dataset_protocol.json').read_text())
    start = min(w.date.min(), s.date.min() if len(s) else w.date.min()); end = max(w.date.max(), s.date.max() if len(s) else w.date.max())
    dates = pd.date_range(start, end, freq='D')
    out = assert_not_source_data(Path(out)); out.mkdir(parents=True, exist_ok=True)

    teams = pl[['team_id', 'team_name']].drop_duplicates().sort_values('team_id').assign(is_synthetic=False)
    players = pl.assign(is_synthetic=False)
    fx = fx.assign(competition_type=fx.competition_type.fillna('league'), is_synthetic=False)
    team_of = pl.set_index('player_id').team_id
    # A fixture_id may be shared by both teams of a match: join on the fixture AND the player's own team.
    ap = ap.assign(team_id=ap.player_id.map(team_of)).merge(fx[['fixture_id', 'team_id', 'match_date']], on=['fixture_id', 'team_id'], how='left')
    if ap.match_date.isna().any():
        raise ContractError(f"appearances.csv: {int(ap.match_date.isna().sum())} rows whose fixture_id is not a fixture of the player's team")
    ap['match_role'] = ap.match_role.where(ap.match_role.notna(), pd.Series(np.where(ap.minutes_played > 0, 'starter', 'not_selected'), index=ap.index))
    ap['starter'] = ap.match_role.eq('starter')
    for c in ['goals', 'assists', 'yellow_cards', 'red_cards']: ap[c] = ap[c].fillna(0).astype(int)
    ap = ap.assign(is_synthetic=False)
    s = s.assign(session_type=s.session_type.fillna('training'), logged=True, srpe=s.rpe * s.duration_min, is_synthetic=False)
    s.insert(0, 'session_id', [f'S{i + 1:08d}' for i in range(len(s))])
    # Injury events: days missed / games missed known only for completed episodes.
    inj = inj.copy()
    inj['censored_at_end'] = inj.return_date.isna() | (inj.return_date > end)
    ret = inj.return_date.fillna(end + pd.Timedelta(days=1))
    inj['days_missed'] = np.where(inj.return_date.notna(), (inj.return_date - inj.injury_onset_date).dt.days, np.nan)
    inj['team_id'] = inj.player_id.map(team_of)
    inj['games_missed'] = [int(((fx.team_id == r.team_id) & (fx.match_date >= r.injury_onset_date) & (fx.match_date < rr)).sum()) for r, rr in zip(inj.itertuples(), ret)]
    inj['severity'] = inj.severity.fillna('unknown'); inj['injury_body_area'] = inj.injury_body_area.fillna('unspecified')
    inj.insert(0, 'injury_event_id', [f'I{i + 1:06d}' for i in range(len(inj))])
    inj['is_synthetic'] = False
    ill = ill.assign(team_id=ill.player_id.map(team_of), censored_at_end=False, is_synthetic=False)
    ill.insert(0, 'illness_event_id', [f'L{i + 1:06d}' for i in range(len(ill))])
    # Full player x day grid (membership = dataset window for every listed player).
    grid = pd.MultiIndex.from_product([players.player_id, dates], names=['player_id', 'date']).to_frame(index=False)
    wd = grid.merge(w, on=['player_id', 'date'], how='left')
    wd['team_id'] = wd.player_id.map(team_of)
    wd['wellness_report_present'] = wd.readiness.notna()
    wd['fatigue_burden'] = 6 - wd.fatigue
    agg = s.groupby(['player_id', 'date']).agg(load=('srpe', 'sum'), session_count=('srpe', 'size')).reset_index()
    wd = wd.merge(agg, on=['player_id', 'date'], how='left')
    key = pd.MultiIndex.from_frame(wd[['player_id', 'date']])
    status = pd.Series('available', index=key).sort_index()
    for r, rr in zip(inj.itertuples(), ret):
        status.loc[(r.player_id, slice(r.injury_onset_date, rr - pd.Timedelta(days=1)))] = 'injured'
    for r in ill.itertuples():
        idx = (r.player_id, slice(r.illness_onset_date, r.illness_onset_date + pd.Timedelta(days=int(r.days_ill) - 1)))
        cur = status.loc[idx]; status.loc[idx] = np.where(cur.eq('injured'), 'injured', 'ill')
    wd['availability_status'] = status.reindex(key).to_numpy()
    wd['rest_day_flag'] = False
    wd['injury_report_present'] = False; wd['self_reported_injury_location'] = None; wd['self_reported_injury_severity'] = None
    wd['illness_report_present'] = wd.availability_status.eq('ill') & wd.wellness_report_present; wd['illness_symptoms'] = None
    wd['is_warmup'] = wd.date < dates[0] + pd.Timedelta(days=WARMUP_DAYS)
    wd['is_synthetic'] = False
    tables = {'players': players, 'teams': teams, 'fixtures': fx, 'appearances': ap, 'training_sessions': s, 'wellness_daily': wd.sort_values(['player_id', 'date']).reset_index(drop=True),
              'injury_events': inj, 'illness_events': ill}
    for name, df in tables.items():
        df.to_parquet(out / f'{name}.parquet', index=False)
    save_json(out / 'dataset_protocol.json', proto)
    save_json(out / 'run_manifest.json', {'source_type': 'real', 'source_folder': str(source), 'timeline': [str(dates[0].date()), str(dates[-1].date())],
                                          'warmup_days': WARMUP_DAYS, 'season_start_month': proto.get('season_start_month', 1), 'season_label': proto.get('season_label'),
                                          'generation_version': 'ingest-1', 'scenario_id': 'club_data', 'seed': None, 'counts': {k: len(v) for k, v in tables.items()}})
    return {k: len(v) for k, v in tables.items()}


def export_contract(run, to, players=None, days=None):
    """Write a dataset back into the CSV contract (used for templates, examples and the round-trip test)."""
    d = dataset_dir(run); to = Path(to); to.mkdir(parents=True, exist_ok=True)
    pl = pd.read_parquet(d / 'players.parquet')
    if players: pl = pl.sort_values(['team_id', 'player_id']).head(players)  # whole squads first
    keep = set(pl.player_id)
    w = pd.read_parquet(d / 'wellness_daily.parquet'); w = w[w.player_id.isin(keep)]
    last = w.date.min() + pd.Timedelta(days=days - 1) if days else w.date.max()
    w = w[w.date <= last]
    fmt = lambda s: pd.to_datetime(s).dt.strftime('%Y-%m-%d')
    pl.assign(date_of_birth=fmt(pl.date_of_birth))[CONTRACT['players.csv']['required'] + [c for c in CONTRACT['players.csv']['optional'] if c in pl]].to_csv(to / 'players.csv', index=False)
    w[w.wellness_report_present].assign(date=lambda x: fmt(x.date))[['player_id', 'date'] + WELLNESS].to_csv(to / 'wellness.csv', index=False)
    s = pd.read_parquet(d / 'training_sessions.parquet'); s = s[s.player_id.isin(keep) & s.logged & (s.date <= last)]
    s.assign(date=fmt(s.date))[['player_id', 'date', 'duration_min', 'rpe', 'session_type']].to_csv(to / 'training_sessions.csv', index=False)
    fx = pd.read_parquet(d / 'fixtures.parquet'); fx = fx[fx.team_id.isin(pl.team_id) & (fx.match_date <= last)]
    fx.assign(match_date=fmt(fx.match_date))[['fixture_id', 'team_id', 'match_date', 'competition_type', 'opponent', 'home']].to_csv(to / 'fixtures.csv', index=False)
    a = pd.read_parquet(d / 'appearances.parquet'); a = a[a.player_id.isin(keep) & a.fixture_id.isin(fx.fixture_id)]
    a[['fixture_id', 'player_id', 'minutes_played', 'match_role', 'goals', 'assists', 'yellow_cards', 'red_cards']].to_csv(to / 'appearances.csv', index=False)
    i = pd.read_parquet(d / 'injury_events.parquet'); i = i[i.player_id.isin(keep) & (i.injury_onset_date <= last)]
    ret = i.return_date.where(i.return_date <= last)
    i.assign(injury_onset_date=fmt(i.injury_onset_date), return_date=fmt(ret))[['player_id', 'injury_onset_date', 'return_date', 'injury_body_area', 'severity']].to_csv(to / 'injuries.csv', index=False)
    l = pd.read_parquet(d / 'illness_events.parquet'); l = l[l.player_id.isin(keep) & (l.illness_onset_date <= last)]
    l.assign(illness_onset_date=fmt(l.illness_onset_date))[['player_id', 'illness_onset_date', 'days_ill', 'symptoms']].to_csv(to / 'illnesses.csv', index=False)
    shutil.copy(d / 'dataset_protocol.json', to / 'dataset_protocol.json')
    return to


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--source'); ap.add_argument('--out'); ap.add_argument('--protocol')
    ap.add_argument('--export-from'); ap.add_argument('--to'); ap.add_argument('--players', type=int); ap.add_argument('--days', type=int)
    a = ap.parse_args()
    if a.export_from:
        print(f'wrote contract CSVs to {export_contract(a.export_from, a.to, a.players, a.days)}'); return
    try:
        print(json.dumps(ingest(a.source, a.out, a.protocol), indent=1))
    except ContractError as e:
        raise SystemExit(f'Data contract check failed:\n{e}')


if __name__ == '__main__':
    main()
