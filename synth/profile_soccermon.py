"""Phase 1: SoccerMon subjective reference profile on the fit partition (TeamA 2020 only).

Read-only over the SoccerMon reference tables. Writes reports/reference/soccermon_profile.json.
Every number is computed from the archive; associations are observational, not causal.
Run: python -m synth.profile_soccermon
"""
import io
import json
import zipfile

import numpy as np
import pandas as pd

from ml.common import save_json, digest
from synth.common import RAW_ZIP, SOCCERMON_PROCESSED, REPORTS, FIT_TEAM, FIT_SEASON, WELLNESS_FIELDS, assert_not_source_data

INTEGER_FIELDS = ['readiness', 'fatigue', 'sleep_quality', 'soreness', 'stress', 'mood']
LAGS = range(1, 8)


def q(series, probs=(0, .05, .25, .5, .75, .95, 1)):
    s = pd.Series(series).dropna()
    return {f'p{int(p * 100)}': float(s.quantile(p)) for p in probs} if len(s) else None


def run_lengths(mask):
    """Lengths of consecutive True runs in a boolean array."""
    runs, n = [], 0
    for v in mask:
        if v:
            n += 1
        elif n:
            runs.append(n); n = 0
    if n:
        runs.append(n)
    return runs


def read_wide(z, name):
    wide = pd.read_csv(z.open(name))
    wide = wide.rename(columns={wide.columns[0]: 'date'})
    wide['date'] = pd.to_datetime(wide.date, format='%d.%m.%Y')
    return wide.set_index('date')


def coverage(cal):
    per = cal.groupby('athlete_id').agg(days=('report_date', 'size'), reports=('wellness_observed', 'sum'),
                                        session_days=('session_count', lambda s: int(s.notna().sum())))
    return {'athletes': int(cal.athlete_id.nunique()), 'athlete_calendar_days': len(cal),
            'date_min': str(cal.report_date.min().date()), 'date_max': str(cal.report_date.max().date()),
            'membership_days_per_athlete': q(per.days),
            'wellness_report_rate_overall': float(cal.wellness_observed.mean()),
            'wellness_report_rate_per_athlete': q(per.reports / per.days),
            'session_day_rate_per_athlete': q(per.session_days / per.days),
            'membership_definition': 'first to last observed wellness/session per athlete-year'}


def marginals(cal):
    out = {}
    for f in WELLNESS_FIELDS:
        v = cal[f].dropna()
        entry = {'n': int(len(v)), 'mean': float(v.mean()), 'sd': float(v.std()), 'quantiles': q(v)}
        if f in INTEGER_FIELDS:
            entry['level_proportions'] = {str(int(k)): float(x) for k, x in v.value_counts(normalize=True).sort_index().items()}
        else:
            entry['share_on_half_hour_grid'] = float(((v * 2) % 1 == 0).mean())
        out[f] = entry
    return out


def player_effects(cal):
    out = {}
    for f in WELLNESS_FIELDS:
        g = cal.groupby('athlete_id')[f]
        means, sds, counts = g.mean(), g.std(), g.count()
        keep = counts >= 14
        between, within = float(means[keep].var()), float((sds[keep] ** 2).mean())
        out[f] = {'athletes_with_14plus_reports': int(keep.sum()), 'grand_mean': float(cal[f].mean()),
                  'between_athlete_sd_of_means': float(np.sqrt(between)), 'mean_within_athlete_sd': float(np.sqrt(within)),
                  'icc_approx': between / (between + within) if between + within > 0 else None,
                  'athlete_mean_quantiles': q(means[keep]), 'athlete_within_sd_quantiles': q(sds[keep]),
                  'athletes_with_zero_within_sd': int((sds[keep] == 0).sum())}
    return out


def demeaned(cal):
    d = cal[['athlete_id', 'report_date'] + WELLNESS_FIELDS].copy()
    for f in WELLNESS_FIELDS:
        d[f] = d[f] - d.groupby('athlete_id')[f].transform('mean')
    return d


def autocorrelation(cal, dm):
    out = {}
    for f in WELLNESS_FIELDS:
        lags = {}
        for k in LAGS:
            # Calendar is gap-free per athlete-season, so shift(k) is exactly k calendar days.
            lagged = dm.groupby('athlete_id')[f].shift(k)
            pair = pd.concat([dm[f], lagged], axis=1).dropna()
            lags[str(k)] = {'r': float(pair.corr().iloc[0, 1]), 'n_pairs': int(len(pair))} if len(pair) > 30 else None
        out[f] = lags
    return out


def correlations(cal, dm):
    within = dm[WELLNESS_FIELDS].corr()
    between = cal.groupby('athlete_id')[WELLNESS_FIELDS].mean().corr()
    to = lambda m: {a: {b: float(m.loc[a, b]) for b in WELLNESS_FIELDS} for a in WELLNESS_FIELDS}
    return {'within_athlete_pearson': to(within), 'between_athlete_means_pearson': to(between),
            'note': 'Pairwise complete. Direction of soreness/stress/mood is NOT verified; signs here are empirical evidence only.'}


def weekday_patterns(cal, dm):
    wd = cal.report_date.dt.dayofweek
    return {'wellness_report_rate': {str(k): float(v) for k, v in cal.wellness_observed.groupby(wd).mean().items()},
            'session_day_rate': {str(k): float(v) for k, v in cal.session_count.notna().groupby(wd).mean().items()},
            'readiness_mean_deviation': {str(k): float(v) for k, v in dm.readiness.groupby(wd).mean().items()},
            'mean_daily_load_on_session_days': {str(k): float(v) for k, v in cal.load.groupby(wd).mean().items()},
            'weekday_index': '0=Monday'}


def missingness(cal):
    gaps, streaks, trans = [], [], {'report_after_report': [], 'report_after_missing': []}
    for _, g in cal.sort_values('report_date').groupby('athlete_id'):
        obs = g.wellness_observed.to_numpy()
        gaps += run_lengths(~obs); streaks += run_lengths(obs)
        prev, cur = obs[:-1], obs[1:]
        trans['report_after_report'] += list(cur[prev]); trans['report_after_missing'] += list(cur[~prev])
    partial = cal[cal.wellness_observed][WELLNESS_FIELDS].isna().any(axis=1)
    return {'p_report_given_report_yesterday': float(np.mean(trans['report_after_report'])),
            'p_report_given_missing_yesterday': float(np.mean(trans['report_after_missing'])),
            'missing_gap_length_quantiles': q(gaps), 'missing_gap_count': len(gaps),
            'missing_gap_length_counts': {str(k): int(v) for k, v in pd.Series(gaps).value_counts().sort_index().head(15).items()},
            'report_streak_length_quantiles': q(streaks),
            'reports_with_some_field_missing_rate': float(partial.mean()),
            'note': 'Gaps are within inferred membership windows; leading/trailing absence is outside the window by construction.'}


def training(sessions, cal):
    s = sessions
    per_day = s.groupby(['athlete_id', 'report_date']).size()
    daily = cal.load.dropna()
    return {'sessions': len(s), 'session_days': int(len(per_day)),
            'sessions_per_session_day': {str(k): float(v) for k, v in per_day.value_counts(normalize=True).sort_index().items()},
            'duration_min_quantiles': q(s.duration), 'duration_top_values': {str(k): float(v) for k, v in s.duration.value_counts(normalize=True).head(12).items()},
            'rpe_level_proportions': {str(int(k)): float(v) for k, v in s.rpe.value_counts(normalize=True).sort_index().items()},
            'srpe_quantiles': q(s.srpe), 'srpe_equals_rpe_x_duration': bool((s.srpe == s.rpe * s.duration).all()),
            'zero_duration_or_rpe_rate': float(((s.duration == 0) | (s.rpe == 0)).mean()),
            'daily_load_quantiles_session_days': q(daily),
            'rpe_duration_corr': float(s[['rpe', 'duration']].corr().iloc[0, 1]),
            'note': 'No session record is ambiguous between rest and non-reporting; the pipeline keeps it missing (NaN), never zero.'}


def load_wellness(cal, dm):
    """Observed within-athlete association between today's load and next-day wellness deviation."""
    c = cal.sort_values(['athlete_id', 'report_date']).copy()
    c['load_z'] = c.groupby('athlete_id').load.transform(lambda x: (x - x.mean()) / x.std())
    c['load_7d'] = c.groupby('athlete_id').load.transform(lambda x: x.rolling(7, min_periods=4).mean())
    c['load_7d_z'] = c.groupby('athlete_id').load_7d.transform(lambda x: (x - x.mean()) / x.std())
    out = {}
    for f in WELLNESS_FIELDS:
        nxt = dm.loc[c.index, f].groupby(c.athlete_id).shift(-1)
        p1 = pd.concat([c.load_z, nxt], axis=1).dropna()
        p7 = pd.concat([c.load_7d_z, nxt], axis=1).dropna()
        out[f] = {'corr_load_t_vs_next_day_deviation': float(p1.corr().iloc[0, 1]) if len(p1) > 30 else None, 'n': int(len(p1)),
                  'corr_load7d_mean_vs_next_day_deviation': float(p7.corr().iloc[0, 1]) if len(p7) > 30 else None, 'n_7d': int(len(p7))}
    # Next-day readiness after a session day vs after a day without a session record.
    c['next_ready_dev'] = dm.loc[c.index, 'readiness'].groupby(c.athlete_id).shift(-1)
    after = c.groupby(c.session_count.notna()).next_ready_dev.agg(['mean', 'count'])
    out['next_day_readiness_deviation_by_session_record'] = {('session_day' if k else 'no_session_record'): {'mean': float(r['mean']), 'n': int(r['count'])} for k, r in after.iterrows()}
    out['note'] = 'Observational within-athlete associations on TeamA 2020; not causal, confounded by schedule.'
    return out


def injuries(inj, ath):
    rows = []
    for r in inj.itertuples():
        for site, sev in json.loads(r.report).items():
            rows.append({'athlete_id': r.athlete_id, 'date': r.report_date, 'site': site, 'severity': sev})
    x = pd.DataFrame(rows)
    if x.empty:
        return {'reports': 0}
    x = x.sort_values(['athlete_id', 'site', 'date'])
    gap = x.groupby(['athlete_id', 'site']).date.diff().dt.days
    x['episode_start'] = gap.isna() | (gap > 7)
    per = x.groupby('athlete_id').size().reindex(ath, fill_value=0)
    return {'report_rows': int(len(inj)), 'site_entries': int(len(x)), 'athletes_with_any': int((per > 0).sum()), 'athletes_total': len(ath),
            'entries_per_athlete_quantiles': q(per), 'severity_proportions': {k: float(v) for k, v in x.severity.value_counts(normalize=True).items()},
            'site_proportions_top': {k: float(v) for k, v in x.site.value_counts(normalize=True).head(15).items()},
            'descriptive_episodes_same_site_gap_gt7d': int(x.episode_start.sum()),
            'note': 'Self-reported, arbitrary cadence; not time-loss injuries. Episode count uses a descriptive 7-day same-site gap rule only.'}


def illness(z, ath, start, end):
    ill = pd.read_csv(z.open('subjective/illness/illness.csv'))
    ill['date'] = pd.to_datetime(ill.timestamp, format='%d.%m.%Y')
    ill = ill[ill.player_name.isin(ath) & ill.date.between(start, end)]
    probs = pd.Series([p for v in ill.problems for p in json.loads(v)])
    return {'reports': int(len(ill)), 'athletes_with_any': int(ill.player_name.nunique()),
            'problem_counts': {k: int(v) for k, v in probs.value_counts().items()}}


def game_performance(z, ath, start, end):
    gp = pd.read_csv(z.open('subjective/game-performance/game-performance.csv'))
    date_col = [c for c in gp.columns if c not in ('player_name',) and not c.endswith('performance')]
    gp['date'] = pd.to_datetime(gp[date_col[0]], format='%d.%m.%Y')
    gp = gp[gp.player_name.isin(ath) & gp.date.between(start, end)]
    rating_cols = [c for c in gp.columns if c.endswith('performance')]
    dates = pd.Series(sorted(gp.date.unique()))
    return {'columns': list(gp.columns.drop('date')), 'reports': int(len(gp)), 'athletes': int(gp.player_name.nunique()),
            'distinct_dates': int(len(dates)), 'days_between_distinct_dates': q(dates.diff().dt.days),
            'reports_per_date': q(gp.groupby('date').size()),
            'ratings': {c: {'quantiles': q(gp[c]), 'mean': float(gp[c].mean())} for c in rating_cols},
            'rating_correlations': gp[rating_cols].corr().round(3).to_dict(),
            'note': 'Self-rated; dates are a proxy for match days only where reported. Absence of a report is not absence of a match.'}


def derived_formula_check(z, ath):
    """Which formula reproduces the archive's precomputed ATL/CTL/ACWR/monotony/strain? Compared on TeamA 2020 athletes."""
    tables = {n: read_wide(z, f'subjective/training-load/{n}.csv') for n in ['daily_load', 'weekly_load', 'atl', 'ctl28', 'ctl42', 'acwr', 'monotony', 'strain']}
    dl = tables['daily_load'][[a for a in ath if a in tables['daily_load']]]
    dl = dl[dl.index.year == 2020]
    def score(pred, name):
        ref = tables[name].reindex(index=pred.index, columns=pred.columns)
        diff = (pred - ref).abs().stack()
        return {'max_abs_diff': float(diff.max()), 'share_within_0_01': float((diff < 0.01).mean()), 'n': int(diff.size)}
    cand = {
        'weekly_load': {'rolling_sum_7': dl.rolling(7, min_periods=1).sum()},
        'atl': {'rolling_mean_7': dl.rolling(7, min_periods=1).mean(), 'ewma_span_7': dl.ewm(span=7, adjust=False).mean(), 'ewma_alpha_1_7': dl.ewm(alpha=1 / 7, adjust=False).mean()},
        'ctl28': {'rolling_mean_28': dl.rolling(28, min_periods=1).mean(), 'ewma_span_28': dl.ewm(span=28, adjust=False).mean(), 'ewma_alpha_1_28': dl.ewm(alpha=1 / 28, adjust=False).mean()},
        'ctl42': {'rolling_mean_42': dl.rolling(42, min_periods=1).mean(), 'ewma_span_42': dl.ewm(span=42, adjust=False).mean(), 'ewma_alpha_1_42': dl.ewm(alpha=1 / 42, adjust=False).mean()},
        'monotony': {'mean7_over_sd7_ddof1': dl.rolling(7, min_periods=2).mean() / dl.rolling(7, min_periods=2).std(),
                     'mean7_over_sd7_ddof0': dl.rolling(7, min_periods=1).mean() / dl.rolling(7, min_periods=1).std(ddof=0)},
    }
    out = {name: {k: score(v, name) for k, v in c.items()} for name, c in cand.items()}
    out['daily_load_vs_session_json'] = 'see daily_load_check'
    out['note'] = 'Archive fills days without sessions with 0. Matching formulas document the source convention; the pipeline does not use these files.'
    return out, tables['daily_load']


def daily_load_check(sessions, archive_daily, ath):
    s = sessions.groupby(['athlete_id', 'report_date']).srpe.sum().unstack(0)
    s = s.reindex(columns=[a for a in ath if a in archive_daily.columns])
    ref = archive_daily.reindex(index=s.index, columns=s.columns)
    diff = (s - ref).abs().stack()
    return {'session_days_compared': int(diff.size), 'share_exact_match': float((diff < 1e-9).mean()), 'max_abs_diff': float(diff.max())}


def main():
    cal_all = pd.read_parquet(SOCCERMON_PROCESSED / 'calendar.parquet')
    cal = cal_all[(cal_all.team_id == FIT_TEAM) & (cal_all.season == FIT_SEASON)].sort_values(['athlete_id', 'report_date']).reset_index(drop=True)
    ath = sorted(cal.athlete_id.unique()); start, end = cal.report_date.min(), cal.report_date.max()
    sessions = pd.read_parquet(SOCCERMON_PROCESSED / 'sessions.parquet')
    sessions = sessions[sessions.athlete_id.isin(ath) & (sessions.report_date.dt.year == FIT_SEASON)]
    inj = pd.read_parquet(SOCCERMON_PROCESSED / 'injuries.parquet')
    inj = inj[inj.athlete_id.isin(ath) & (inj.report_date.dt.year == FIT_SEASON)]
    dm = demeaned(cal)
    with zipfile.ZipFile(RAW_ZIP) as z:
        formulas, archive_daily = derived_formula_check(z, ath)
        profile = {
            'source': {'archive_sha256': digest(RAW_ZIP), 'processed_calendar_sha256': digest(SOCCERMON_PROCESSED / 'calendar.parquet'),
                       'fit_partition': f'{FIT_TEAM} {FIT_SEASON}', 'citation': 'Midoglu et al. (2024) SoccerMon, Zenodo 10033832, CC BY 4.0'},
            'coverage': coverage(cal), 'marginals': marginals(cal), 'player_effects': player_effects(cal),
            'autocorrelation': autocorrelation(cal, dm), 'correlations': correlations(cal, dm),
            'weekday': weekday_patterns(cal, dm), 'missingness': missingness(cal), 'training': training(sessions, cal),
            'load_wellness_association': load_wellness(cal, dm), 'injury_reports': injuries(inj, ath),
            'illness': illness(z, ath, start, end), 'game_performance': game_performance(z, ath, start, end),
            'derived_formula_check': formulas, 'daily_load_check': daily_load_check(sessions, archive_daily, ath),
        }
    out = assert_not_source_data(REPORTS / 'reference/soccermon_profile.json')
    save_json(out, profile)
    print(json.dumps({'written': str(out.relative_to(REPORTS.parent)), 'athletes': profile['coverage']['athletes'], 'rows': profile['coverage']['athlete_calendar_days']}))


if __name__ == '__main__':
    main()
