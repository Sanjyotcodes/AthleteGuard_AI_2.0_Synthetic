"""Phase 1: Caribou (dcaribou/transfermarkt-datasets, CC0-1.0) match-exposure reference profile.

Reference cohort: Danish Superliga (DK1) clubs, seasons 2020-2023 (five-substitute era, complete
appearance + lineup coverage), including all their tracked competitions for fixture congestion.
DK1 2024 is reserved as an untouched holdout; 2025 is partial and excluded.
Men's professional football: patterns are used for a women's synthetic cohort only as
domain-shifted, ASSUMPTION-tagged exposure templates, never as measurements of the cohort.

Writes reports/reference/caribou_profile.json and data/reference/caribou/normalized/*.parquet.
Run: python -m synth.profile_caribou
"""
import hashlib
import json

import numpy as np
import pandas as pd

from ml.common import save_json
from synth.common import REFERENCE, REPORTS, assert_not_source_data

SNAPSHOT = REFERENCE / 'caribou/snapshot_2026-09-05'
LEAGUE = 'DK1'
FIT_SEASONS = [2020, 2021, 2022, 2023]
HOLDOUT_SEASONS = [2024]
POSITION_GROUPS = ['Goalkeeper', 'Defender', 'Midfield', 'Attack']


def q(s, probs=(0, .05, .25, .5, .75, .95, 1)):
    s = pd.Series(s).dropna()
    return {f'p{int(p * 100)}': float(s.quantile(p)) for p in probs} if len(s) else None


def props(s):
    return {str(k): float(v) for k, v in pd.Series(s).value_counts(normalize=True).sort_index().items()}


def read(name, **kw):
    return pd.read_csv(SNAPSHOT / f'{name}.csv.gz', **kw)


def club_matches(games, seasons):
    league = games[(games.competition_id == LEAGUE) & games.season.isin(seasons)]
    clubs = pd.concat([league[['season', 'home_club_id']].rename(columns={'home_club_id': 'club_id'}),
                       league[['season', 'away_club_id']].rename(columns={'away_club_id': 'club_id'})]).drop_duplicates()
    g = games[games.season.isin(seasons)]
    long = pd.concat([g.assign(club_id=g.home_club_id, home=True), g.assign(club_id=g.away_club_id, home=False)])
    long = long.merge(clubs, on=['season', 'club_id'])
    return long[['club_id', 'season', 'game_id', 'date', 'competition_id', 'competition_type', 'home']].sort_values(['club_id', 'season', 'date'])


def calendar_stats(cm):
    rests, per_club, windows, breaks = [], [], {7: [], 14: [], 28: []}, []
    for _, g in cm.groupby(['club_id', 'season']):
        d = g.date.sort_values().reset_index(drop=True)
        gaps = d.diff().dt.days.dropna()
        rests += list(gaps); breaks.append(float(gaps.max()) if len(gaps) else np.nan)
        per_club.append(len(d))
        s = pd.Series(1, index=d).groupby(level=0).sum()
        daily = s.reindex(pd.date_range(d.min(), d.max()), fill_value=0)
        for w in windows:
            windows[w] += list(daily.rolling(w).sum().dropna())
    rests = pd.Series(rests)
    return {'club_seasons': len(per_club), 'matches_per_club_season': q(per_club),
            'days_between_club_matches': q(rests), 'days_between_counts': {str(k): int(v) for k, v in rests.value_counts().sort_index().head(20).items()},
            'share_rest_le_3_days': float((rests <= 3).mean()), 'same_day_double_matches': int((rests == 0).sum()),
            'longest_gap_per_club_season': q(breaks),
            'matches_in_rolling_window': {f'{w}d': q(v) for w, v in windows.items()},
            'competition_type_mix': props(cm.competition_type)}


def exposure(cm, lineups, apps, players):
    li = lineups.merge(cm[['game_id', 'club_id', 'season']], on=['game_id', 'club_id'])
    ap = apps.rename(columns={'player_club_id': 'club_id'})[['game_id', 'player_id', 'club_id', 'minutes_played', 'goals', 'assists', 'yellow_cards', 'red_cards']]
    x = li.merge(ap, on=['game_id', 'player_id', 'club_id'], how='left', validate='one_to_one')
    x = x.merge(players[['player_id', 'position']], on='player_id', how='left')
    x['role'] = np.where(x.type == 'starting_lineup', 'starter', np.where(x.minutes_played.fillna(0) > 0, 'sub_used', 'unused_sub'))
    apps_without_lineup = int(len(ap.merge(cm[['game_id', 'club_id']], on=['game_id', 'club_id']).merge(li[['game_id', 'player_id']], on=['game_id', 'player_id'], how='left', indicator=True).query('_merge=="left_only"')))
    out = {'lineup_rows': len(x), 'role_proportions': props(x.role), 'appearances_without_lineup_row': apps_without_lineup,
           'unused_subs_with_appearance_row': int(((x.role == 'unused_sub') & x.minutes_played.notna()).sum()),
           'starter_minutes': q(x.loc[x.role == 'starter', 'minutes_played']),
           'starter_full_match_share_ge_90': float((x.loc[x.role == 'starter', 'minutes_played'] >= 90).mean()),
           'sub_used_minutes': q(x.loc[x.role == 'sub_used', 'minutes_played']),
           'starters_missing_minutes': int(x.loc[x.role == 'starter', 'minutes_played'].isna().sum()), 'by_position': {}}
    for pos in POSITION_GROUPS:
        p = x[x.position == pos]
        st = p.loc[p.role == 'starter', 'minutes_played']
        mins = p.minutes_played.fillna(0); n90 = mins.sum() / 90
        out['by_position'][pos] = {'lineup_rows': len(p), 'role_proportions': props(p.role), 'starter_full_match_share': float((st >= 90).mean()),
                                   'starter_minutes': q(st), 'sub_used_minutes': q(p.loc[p.role == 'sub_used', 'minutes_played']),
                                   'per90': {k: float(p[k].fillna(0).sum() / n90) if n90 else None for k in ['goals', 'assists', 'yellow_cards', 'red_cards']}}
    return x, out


def player_seasons(x, cm):
    """Per player-club-season sequences over every club match (not listed = unknown status, not injury)."""
    rows, streaks = [], []
    for (club, season), games in cm.groupby(['club_id', 'season']):
        order = games.sort_values('date').game_id.tolist()
        sub = x[(x.club_id == club) & (x.season == season)]
        for pid, p in sub.groupby('player_id'):
            role = p.set_index('game_id').role.reindex(order)
            started = (role == 'starter').to_numpy()
            listed = role.notna()
            first, last = np.flatnonzero(listed)[[0, -1]]
            span = role.iloc[first:last + 1]
            rows.append({'player_id': pid, 'club_id': club, 'season': season, 'position': p.position.iloc[0], 'club_matches': len(order),
                         'listed': int(listed.sum()), 'starts': int(started.sum()), 'sub_used': int((role == 'sub_used').sum()),
                         'minutes': float(p.minutes_played.fillna(0).sum()), 'span_matches': len(span), 'unlisted_within_span': int(span.isna().sum())})
            n = 0
            for s in started[first:last + 1]:
                if s: n += 1
                elif n: streaks.append(n); n = 0
            if n: streaks.append(n)
    ps = pd.DataFrame(rows)
    ps['start_share_of_club_matches'] = ps.starts / ps.club_matches
    squad = ps.groupby(['club_id', 'season']).size()
    regulars = ps[ps.start_share_of_club_matches >= .5].groupby(['club_id', 'season']).size()
    return ps, {'player_club_seasons': len(ps), 'squad_size_listed_players': q(squad), 'regular_starters_ge50pct': q(regulars),
                'start_share_distribution': q(ps.start_share_of_club_matches),
                'start_share_by_position': {pos: q(ps.loc[ps.position == pos, 'start_share_of_club_matches']) for pos in POSITION_GROUPS},
                'minutes_per_player_season': q(ps.minutes), 'consecutive_starts_runs': q(streaks),
                'unlisted_within_span_share': float(ps.unlisted_within_span.sum() / ps.span_matches.sum()),
                'note': 'Unlisted matches inside a player span mix injury, illness, selection and transfer; Caribou cannot separate them.'}


def profiles(players, ps):
    p = players[players.player_id.isin(ps.player_id.unique())].copy()
    first_season = ps.groupby('player_id').season.min()
    p['age_at_season_start'] = (pd.to_datetime(p.player_id.map(first_season).astype('Int64').astype(str) + '-07-01') - pd.to_datetime(p.date_of_birth)).dt.days / 365.25
    return {'players': len(p), 'position_proportions': props(p.position), 'sub_position_proportions': props(p.sub_position),
            'foot_proportions': props(p.foot.fillna('missing')), 'foot_by_position': {pos: props(p.loc[p.position == pos, 'foot'].fillna('missing')) for pos in POSITION_GROUPS},
            'age_at_first_reference_season': q(p.age_at_season_start), 'height_cm_mens_reference_only': q(p.height_in_cm),
            'note': "Men's professionals. Age shape may inform an ASSUMPTION; height is NOT transferable to the women's cohort."}


def main():
    hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(SNAPSHOT.glob('*.csv.gz'))}
    games = read('games', parse_dates=['date'])
    players = read('players')
    lineups = read('game_lineups', usecols=['game_id', 'player_id', 'club_id', 'type', 'position']).rename(columns={'position': 'lineup_position'})
    apps = read('appearances', usecols=['game_id', 'player_id', 'player_club_id', 'minutes_played', 'goals', 'assists', 'yellow_cards', 'red_cards'])
    lineup_dups = int(lineups.duplicated(['game_id', 'player_id']).sum())
    lineups = lineups.drop_duplicates(['game_id', 'player_id', 'club_id'])
    result = {'source': {'dataset': 'dcaribou/transfermarkt-datasets', 'license': 'CC0-1.0 (repository)', 'snapshot_last_modified': '2026-09-05',
                         'download_base': 'https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/', 'sha256': hashes,
                         'league': LEAGUE, 'fit_seasons': FIT_SEASONS, 'holdout_seasons': HOLDOUT_SEASONS,
                         'lineup_duplicate_game_player_rows': lineup_dups,
                         'rights_note': 'Repository is CC0; underlying Transfermarkt-derived facts. Used for aggregate exposure templates only; no player identity is carried into synthetic data.'}}
    for split, seasons in [('fit', FIT_SEASONS), ('holdout', HOLDOUT_SEASONS)]:
        cm = club_matches(games, seasons)
        x, exp = exposure(cm, lineups, apps, players)
        ps, pss = player_seasons(x, cm)
        result[split] = {'calendar': calendar_stats(cm), 'exposure': exp, 'player_seasons': pss}
        if split == 'fit':
            result['fit']['profiles'] = profiles(players, ps)
            norm = assert_not_source_data(REFERENCE / 'caribou/normalized')
            norm.mkdir(parents=True, exist_ok=True)
            cm.to_parquet(norm / 'club_matches_fit.parquet', index=False)
            x.to_parquet(norm / 'match_roles_fit.parquet', index=False)
            ps.to_parquet(norm / 'player_seasons_fit.parquet', index=False)
    out = assert_not_source_data(REPORTS / 'reference/caribou_profile.json')
    save_json(out, result)
    print(json.dumps({'written': str(out.relative_to(REPORTS.parent)), 'fit_club_seasons': result['fit']['calendar']['club_seasons'],
                      'fit_player_seasons': result['fit']['player_seasons']['player_club_seasons']}))


if __name__ == '__main__':
    main()
