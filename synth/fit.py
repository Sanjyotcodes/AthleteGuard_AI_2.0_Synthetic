"""Phase 2: fit generator parameters from the approved fit partitions only.

SoccerMon TeamA 2020 and Caribou DK1 2020-2023. Stores aggregate parameters (quantile grids,
probabilities, matrices) in data/synthetic/fitted_params.json - never individual source records.
Run: python -m synth.fit
"""
import json

import numpy as np
import pandas as pd

from ml.common import save_json, digest
from synth.common import SOCCERMON_PROCESSED, REFERENCE, SYNTHETIC, FIT_TEAM, FIT_SEASON, WELLNESS_FIELDS, SCALES, RAW_ZIP, assert_not_source_data

GRID = np.linspace(0, 1, 41)
CA_NORM = REFERENCE / 'caribou/normalized'
POSITIONS = ['Goalkeeper', 'Defender', 'Midfield', 'Attack']


def grid(values):
    v = pd.Series(values).dropna().to_numpy(dtype=float)
    return [float(x) for x in np.quantile(v, GRID)] if len(v) else None


def pmf(values):
    s = pd.Series(values).dropna().value_counts(normalize=True).sort_index()
    return {str(k): float(v) for k, v in s.items()}


def nearest_psd(m):
    w, v = np.linalg.eigh((m + m.T) / 2)
    m2 = v @ np.diag(np.clip(w, 1e-3, None)) @ v.T
    d = np.sqrt(np.diag(m2))
    return m2 / np.outer(d, d)


def fit_gap_mixture(gaps):
    """Two-type geometric mixture for missed-report run lengths (short lapses vs longer absences), grid MLE."""
    k = np.asarray(gaps, dtype=float)
    best = None
    for q in np.linspace(0.5, 0.99, 50):
        for rs in np.linspace(0.3, 0.98, 35):
            for rl in np.linspace(0.02, 0.4, 39):
                ll = np.log(q * rs * (1 - rs) ** (k - 1) + (1 - q) * rl * (1 - rl) ** (k - 1)).sum()
                if best is None or ll > best[0]:
                    best = (ll, q, rs, rl)
    return {'p_short': float(best[1]), 'return_prob_short': float(best[2]), 'return_prob_long': float(best[3]),
            'n_gaps': len(k), 'max_gap_included': 60, 'log_likelihood': float(best[0])}


def fit_soccermon():
    cal = pd.read_parquet(SOCCERMON_PROCESSED / 'calendar.parquet')
    cal = cal[(cal.team_id == FIT_TEAM) & (cal.season == FIT_SEASON)].sort_values(['athlete_id', 'report_date']).reset_index(drop=True)
    ses = pd.read_parquet(SOCCERMON_PROCESSED / 'sessions.parquet')
    ses = ses[ses.athlete_id.isin(cal.athlete_id.unique()) & (ses.report_date.dt.year == FIT_SEASON)]
    inj = pd.read_parquet(SOCCERMON_PROCESSED / 'injuries.parquet')
    inj = inj[inj.athlete_id.isin(cal.athlete_id.unique()) & (inj.report_date.dt.year == FIT_SEASON)]

    fields = {}
    dm = cal[['athlete_id'] + WELLNESS_FIELDS].copy()
    for f in WELLNESS_FIELDS:
        g = cal.groupby('athlete_id')[f]
        keep = g.count() >= 14
        dm[f] = cal[f] - g.transform('mean')
        acf = {}
        for k in (1, 7):
            lag = dm.groupby('athlete_id')[f].shift(k)
            acf[k] = float(pd.concat([dm[f], lag], axis=1).dropna().corr().iloc[0, 1])
        step = 0.5 if f == 'sleep_duration_hours' else 1.0
        within_var = float((g.std()[keep] ** 2).mean())
        fields[f] = {'level_pmf': pmf(cal[f]) if f != 'sleep_duration_hours' else None,
                     'grand_mean': float(cal[f].mean()), 'between_sd': float(g.mean()[keep].std()),
                     'within_sd_grid': grid(g.std()[keep]), 'phi_lag1': acf[1], 'acf_lag7': acf[7], 'scale': list(SCALES[f]),
                     'step': step, 'observed_range': [float(cal[f].min()), float(cal[f].max())],
                     # Share of observed within-athlete variance not due to integer/half-hour rounding (uniform rounding noise step^2/12).
                     'rounding_attenuation': max(0.3, (within_var - step ** 2 / 12) / within_var)}
    corr = nearest_psd(dm[WELLNESS_FIELDS].corr().to_numpy())

    # Load response: corr(load z_t, next-day deviation) within athlete.
    c = cal.copy()
    c['load_z'] = c.groupby('athlete_id').load.transform(lambda x: (x - x.mean()) / x.std())
    load_stats = c.groupby('athlete_id').load.agg(['mean', 'std']).dropna()
    for f in WELLNESS_FIELDS:
        nxt = dm[f].groupby(c.athlete_id).shift(-1)
        fields[f]['load_beta'] = float(pd.concat([c.load_z, nxt], axis=1).dropna().corr().iloc[0, 1])

    # Reporting: per-athlete Markov transition probabilities (comonotone sampling by quantile).
    prr, prm, gaps = [], [], []
    for _, g in cal.groupby('athlete_id'):
        o = g.wellness_observed.to_numpy(); prev, cur = o[:-1], o[1:]
        if prev.sum() > 10 and (~prev).sum() > 5:
            prr.append(cur[prev].mean()); prm.append(cur[~prev].mean())
        n_ = 0
        for v in o:
            if not v: n_ += 1
            elif n_: gaps.append(n_); n_ = 0
    gap_mix = fit_gap_mixture([x for x in gaps if x <= 60])
    # Training.
    wd = cal.report_date.dt.dayofweek
    session_rate_wd = cal.session_count.notna().groupby(wd).mean()
    per_ath_session_rate = cal.groupby('athlete_id').session_count.apply(lambda s: s.notna().mean())
    mean_load_wd = cal.load.groupby(wd).mean()
    per_day = ses.groupby(['athlete_id', 'report_date']).size()
    z = ses[['rpe', 'duration']].rank(pct=True)
    rpe_dur_rho = float(np.corrcoef(*[np.clip(z[col], 1e-4, 1 - 1e-4) for col in ['rpe', 'duration']])[0, 1])

    # Background complaints (A9).
    sites = []
    for r in inj.itertuples():
        for site, sev in json.loads(r.report).items():
            sites.append((r.athlete_id, r.report_date, site, sev))
    sx = pd.DataFrame(sites, columns=['athlete_id', 'date', 'site', 'severity']).sort_values(['athlete_id', 'site', 'date'])
    gap = sx.groupby(['athlete_id', 'site']).date.diff().dt.days
    episodes = int((gap.isna() | (gap > 7)).sum())
    ath = cal.athlete_id.nunique(); complainers = sx.athlete_id.nunique()
    years = cal.groupby('athlete_id').size().sum() / 365.25

    return {
        'fields': fields, 'field_order': WELLNESS_FIELDS, 'within_corr': corr.tolist(),
        'reporting': {'p_rr_grid': grid(prr), 'p_rm_grid': grid(prm), 'athletes': len(prr), 'gap_mixture': gap_mix},
        'training': {'session_rate_by_weekday': [float(session_rate_wd[i]) for i in range(7)],
                     'per_athlete_session_rate_grid': grid(per_ath_session_rate),
                     'load_factor_by_weekday': [float(mean_load_wd[i] / cal.load.mean()) for i in range(7)],
                     'sessions_per_day_pmf': pmf(per_day), 'duration_grid': grid(ses.duration[ses.duration > 0]),
                     'rpe_pmf': pmf(ses.rpe[ses.rpe > 0]), 'rpe_duration_rank_corr': rpe_dur_rho,
                     'athlete_load_mean_grid': grid(load_stats['mean']), 'athlete_load_sd_grid': grid(load_stats['std'])},
        'complaints': {'share_athletes_with_any': complainers / ath, 'episodes_per_complainer_year': episodes / max(complainers, 1) / (years / ath),
                       'site_pmf': pmf(sx.site), 'severity_pmf': pmf(sx.severity)},
    }


def fit_caribou():
    roles = pd.read_parquet(CA_NORM / 'match_roles_fit.parquet')
    matches = pd.read_parquet(CA_NORM / 'club_matches_fit.parquet')
    ps = pd.read_parquet(CA_NORM / 'player_seasons_fit.parquet')
    players = pd.read_csv(REFERENCE / 'caribou/snapshot_2026-09-05/players.csv.gz', usecols=['player_id', 'position', 'sub_position', 'foot', 'date_of_birth'])
    players = players[players.player_id.isin(ps.player_id.unique())]
    gaps, longest, per_season = [], [], []
    for _, g in matches.groupby(['club_id', 'season']):
        d = g.date.sort_values().diff().dt.days.dropna()
        longest.append(d.max()); per_season.append(len(g)); gaps += list(d[d <= 21])
    starters = roles[roles.role == 'starter']
    off = starters.minutes_played[(starters.minutes_played < 90) & (starters.minutes_played >= 1)]
    subs_used = roles[roles.role == 'sub_used'].groupby(['game_id', 'club_id']).size()
    rates = {}
    for pos in POSITIONS:
        p = roles[roles.position == pos]; n90 = p.minutes_played.fillna(0).sum() / 90
        rates[pos] = {k: float(p[k].fillna(0).sum() / n90) for k in ['goals', 'assists', 'yellow_cards', 'red_cards']}
    first = ps.groupby('player_id').season.min()
    age = (pd.to_datetime(players.player_id.map(first).astype(str) + '-07-01') - pd.to_datetime(players.date_of_birth)).dt.days / 365.25
    comp = matches.competition_type.value_counts(normalize=True)
    return {
        'matches_per_team_season_grid': grid(per_season), 'rest_days_pmf_le21': pmf(gaps), 'longest_gap_grid': grid(longest),
        'non_league_share': float(1 - comp.get('domestic_league', 0)),
        'full90_by_position': {pos: float((starters.position.eq(pos) & starters.minutes_played.ge(90)).sum() / starters.position.eq(pos).sum()) for pos in POSITIONS},
        'starter_off_minute_grid': grid(off), 'subs_used_pmf': pmf(subs_used), 'per90': rates,
        'sub_minutes_grid': grid(roles.loc[roles.role == 'sub_used', 'minutes_played'].clip(upper=89)),
        'starters_per_position_mean': {k: float(v) for k, v in starters.groupby(['game_id', 'club_id', 'position']).size().unstack(fill_value=0).mean().items()},
        'start_share_grid_by_position': {pos: grid(ps.loc[ps.position == pos, 'start_share_of_club_matches']) for pos in POSITIONS},
        'position_pmf': pmf(players.position[players.position.isin(POSITIONS)]),
        'foot_pmf_by_position': {pos: pmf(players.loc[players.position == pos, 'foot'].dropna()) for pos in POSITIONS},
        'sub_position_pmf_by_position': {pos: pmf(players.loc[players.position == pos, 'sub_position'].dropna()) for pos in POSITIONS},
        'age_grid': grid(age),
    }


def main():
    params = {'fit_partitions': {'SM': f'{FIT_TEAM} {FIT_SEASON}', 'CA': 'DK1 2020-2023'},
              'inputs_sha256': {'subjective.zip': digest(RAW_ZIP), 'calendar.parquet': digest(SOCCERMON_PROCESSED / 'calendar.parquet'),
                                **{p.name: digest(p) for p in sorted(CA_NORM.glob('*.parquet'))}},
              'quantile_levels': [float(x) for x in GRID], 'soccermon': fit_soccermon(), 'caribou': fit_caribou()}
    out = assert_not_source_data(SYNTHETIC / 'fitted_params.json')
    save_json(out, params)
    sm = params['soccermon']['fields']
    print(json.dumps({f: {k: round(v[k], 3) for k in ['grand_mean', 'between_sd', 'phi_lag1', 'load_beta']} for f, v in sm.items()}, indent=1))


if __name__ == '__main__':
    main()
