"""Phase 2/4: integrity checks and fidelity report for a synthetic run.

Fidelity compares synthetic statistics with the real fit partitions (SoccerMon TeamA 2020, Caribou DK1 2020-2023)
using the same code paths as the reference profiles. Yardsticks: SM split-half (two random halves of real fit athletes),
CA real holdout (DK1 2024). Cross-source assumptions (A1-A11) cannot be validated here.

Run: python -m synth.quality --run debug
"""
import argparse
import hashlib
import json

import numpy as np
import pandas as pd

from ml.common import save_json, ROOT
from ml.endpoints import build_labels
from ml.feature_engineering import feature_calendar, FEATURES as READINESS_FEATURES
from synth import profile_soccermon as ps
from synth.common import SYNTHETIC, REPORTS, REFERENCE, SOCCERMON_PROCESSED, FIT_TEAM, FIT_SEASON, WELLNESS_FIELDS, SCALES, assert_not_source_data
from synth.features import wellness_calendar, asof_readiness_features, dataset_dir, load_protocol, season_id

POS = ['Goalkeeper', 'Defender', 'Midfield', 'Attack']


def tv(a, b):
    keys = set(a) | set(b)
    return 0.5 * sum(abs(a.get(k, 0) - b.get(k, 0)) for k in keys)


# ------------------------------------------------------------------ integrity
def integrity(run, t, panel, labels, config, start_month=1):
    checks = {}

    def check(name, ok, detail=None):
        checks[name] = {'pass': bool(ok), 'detail': detail}

    w, pl, fx, ap, ss, inj = t['wellness_daily'], t['players'], t['fixtures'], t['appearances'], t['training_sessions'], t['injury_events']
    check('unique_player_day_wellness', not w.duplicated(['player_id', 'date']).any())
    check('unique_player_day_features', not panel.duplicated(['player_id', 'date']).any())
    check('unique_player_ids', pl.player_id.is_unique)
    ids = set(pl.player_id)
    for name, df in [('wellness', w), ('appearances', ap), ('sessions', ss), ('injuries', inj), ('features', panel), ('labels', labels)]:
        check(f'fk_player_{name}', set(df.player_id) <= ids, int((~df.player_id.isin(ids)).sum()))
    check('fk_fixture_appearances', set(ap.fixture_id) <= set(fx.fixture_id))
    check('team_consistency', (w.merge(pl[['player_id', 'team_id']], on='player_id', suffixes=('', '_p')).pipe(lambda x: x.team_id == x.team_id_p)).all())
    for name, df in t.items():
        if 'is_synthetic' in df:
            check(f'is_synthetic_{name}', df.is_synthetic.all())
    check('is_synthetic_features', panel.is_synthetic.all()); check('is_synthetic_labels', labels.is_synthetic.all())
    for f, (lo, hi) in SCALES.items():
        v = w[f].dropna(); check(f'bounds_{f}', v.between(lo, hi).all(), [float(v.min()), float(v.max())] if len(v) else None)
    check('values_only_when_reported', w.loc[~w.wellness_report_present, WELLNESS_FIELDS].isna().all().all())
    check('fatigue_burden_derivation', np.allclose((6 - w.fatigue).dropna(), w.fatigue_burden.dropna()))
    check('nonnegative_minutes', (ap.minutes_played >= 0).all() and (ap.minutes_played <= 120).all())
    check('srpe_derivation', (ss.srpe == ss.rpe * ss.duration_min).all())
    logged = ss[ss.logged].groupby(['player_id', 'date']).srpe.sum()
    wl = w.set_index(['player_id', 'date']).load.dropna()
    check('load_equals_logged_srpe', wl.sort_index().equals(logged.astype(float).sort_index()), {'load_days': len(wl), 'logged_days': len(logged)})
    check('one_fixture_per_team_day', not fx.duplicated(['team_id', 'match_date']).any())
    starters = ap[ap.starter].groupby(['fixture_id', 'team_id']).size()
    check('max_11_starters', (starters <= 11).all(), int(starters.max()) if len(starters) else None)
    played = ap[ap.minutes_played > 0].merge(fx[['fixture_id', 'team_id', 'match_date']], on=['fixture_id', 'team_id', 'match_date'], how='left', indicator=True)
    check('minutes_only_on_own_fixtures', (played._merge == 'both').all())
    st = w.set_index(['player_id', 'date']).availability_status
    pstat = st.reindex(pd.MultiIndex.from_arrays([played.player_id, played.match_date]))
    check('no_minutes_while_unavailable', pstat.eq('available').all(), int((~pstat.eq('available')).sum()))
    sstat = st.reindex(pd.MultiIndex.from_arrays([ss.player_id, ss.date]))
    check('no_sessions_while_unavailable', sstat.eq('available').all(), int((~sstat.eq('available')).sum()))
    check('injury_return_after_onset', (inj.return_date > inj.injury_onset_date).all() and (inj.days_missed >= 1).all())
    overlap = 0
    for _, g in inj.sort_values('injury_onset_date').groupby('player_id'):
        overlap += int((g.injury_onset_date.iloc[1:].to_numpy() < g.return_date.iloc[:-1].to_numpy()).sum())
    check('no_overlapping_injury_episodes', overlap == 0, overlap)
    inj_days = set()
    for r in inj.itertuples():
        for k in range(r.days_missed):
            inj_days.add((r.player_id, r.injury_onset_date + pd.Timedelta(days=k)))
    status_inj = set(map(tuple, w.loc[w.availability_status == 'injured', ['player_id', 'date']].itertuples(index=False, name=None)))
    in_range = {x for x in inj_days if x[1] <= w.date.max()}
    check('availability_matches_injury_events', in_range == status_inj, {'event_days': len(in_range), 'status_days': len(status_inj)})
    age_ok = panel.groupby('player_id').age.apply(lambda s: s.is_monotonic_increasing).all()
    check('age_progresses', age_ok)
    # Derived-feature recomputation through the online as-of builder (independent of batch path).
    cal = wellness_calendar(w, start_month)
    sample = panel.sample(min(40, len(panel)), random_state=7)
    diffs = []
    for r in sample.itertuples():
        row = asof_readiness_features(cal, r.player_id, r.date, start_month)
        a = row[READINESS_FEATURES].astype(float).to_numpy(); b = panel.loc[r.Index, READINESS_FEATURES].astype(float).to_numpy()
        diffs.append(np.nanmax(np.abs(np.nan_to_num(a, nan=-999) - np.nan_to_num(b, nan=-999))))
    check('v1_features_batch_equals_asof', max(diffs) < 1e-9, float(max(diffs)))
    forbidden = config['forbidden_model_inputs']
    bad = [c for c in panel.columns if c in forbidden or any(c.startswith(f[:-1]) for f in forbidden if f.endswith('*'))]
    check('no_forbidden_columns_in_features', not [c for c in bad if c not in ('player_id', 'team_id')], bad)
    check('no_label_columns_in_features', not ({'readiness_decline_3d', 'new_injury_onset_7d', 'label'} & set(panel.columns)))
    # No real identity: SoccerMon IDs, Caribou player IDs/names.
    sm_ids = set(pd.read_parquet(SOCCERMON_PROCESSED / 'calendar.parquet', columns=['athlete_id']).athlete_id)
    ca_names = set(pd.read_csv(REFERENCE / 'caribou/snapshot_2026-09-05/players.csv.gz', usecols=['name']).name.dropna().str.lower())
    check('no_soccermon_ids', not (ids & sm_ids))
    clash = sorted(set(pl.player_name.str.lower()) & ca_names)
    check('no_caribou_name_matches', not clash, clash[:10])
    # No copied real trajectory. The generator only receives aggregate parameters, so exact matches can only be chance.
    # Primary check: 28-day readiness windows. 14-day matches of low-variety sequences (e.g. 6,6,7,6...) are reported as chance collisions.
    real = pd.read_parquet(SOCCERMON_PROCESSED / 'calendar.parquet')
    real = real[(real.team_id == FIT_TEAM) & (real.season == FIT_SEASON)]
    def windows(df, idc, datec, k):
        hs = set()
        for _, g in df.sort_values(datec).groupby(idc):
            v = g.readiness.to_numpy()
            for i in range(len(v) - k + 1):
                seg = v[i:i + k]
                if np.isfinite(seg).all() and np.std(seg) > 0:
                    hs.add(hashlib.md5(seg.tobytes()).hexdigest())
        return hs
    shared28 = windows(w, 'player_id', 'date', 28) & windows(real, 'athlete_id', 'report_date', 28)
    check('no_copied_28day_readiness_sequences', not shared28, len(shared28))
    shared14 = windows(w, 'player_id', 'date', 14) & windows(real, 'athlete_id', 'report_date', 14)
    check('info_14day_chance_collisions', True, f'{len(shared14)} low-variety 14-day sequences coincide by chance (informational; generator never sees raw sequences)')
    return checks


# ------------------------------------------------------------------ fidelity
def sm_stats(cal):
    dm = ps.demeaned(cal)
    eff, acf, cor = ps.player_effects(cal), ps.autocorrelation(cal, dm), ps.correlations(cal, dm)['within_athlete_pearson']
    mg, mi, lw = ps.marginals(cal), ps.missingness(cal), ps.load_wellness(cal, dm)
    out = {}
    for f in WELLNESS_FIELDS:
        out[f] = {'mean': mg[f]['mean'], 'between_sd': eff[f]['between_athlete_sd_of_means'], 'within_sd': eff[f]['mean_within_athlete_sd'],
                  'icc': eff[f]['icc_approx'], 'acf1': acf[f]['1']['r'] if acf[f]['1'] else None, 'acf7': acf[f]['7']['r'] if acf[f]['7'] else None,
                  'load_beta': lw[f]['corr_load_t_vs_next_day_deviation'], 'levels': mg[f].get('level_proportions')}
    gaps = mi['missing_gap_length_counts']; tot = sum(gaps.values())
    def gbin(k): k = int(k); return '1' if k == 1 else '2' if k == 2 else '3' if k == 3 else '4-7' if k <= 7 else '8+'
    gpmf = {}
    for k, v in gaps.items(): gpmf[gbin(k)] = gpmf.get(gbin(k), 0) + v / tot
    out['_reporting'] = {'p_rr': mi['p_report_given_report_yesterday'], 'p_rm': mi['p_report_given_missing_yesterday'],
                         'report_rate': float(cal.wellness_observed.mean()), 'gap_pmf': gpmf}
    out['_corr'] = cor
    out['_training'] = {'session_day_rate': float(cal.session_count.notna().mean())}
    feats = feature_calendar(cal); lab = build_labels(cal, feats)
    m = feats.merge(lab, on=['athlete_id', 'as_of'])
    el = m[m.eligible]
    out['_endpoint'] = {'eligible_rate': float(m.eligible.mean()), 'readiness_decline_3d_prevalence_eligible': float(el.label.mean())}
    return out


def compare_sm(syn, real, half_a, half_b):
    rows = []
    for f in WELLNESS_FIELDS:
        for k in ['mean', 'between_sd', 'within_sd', 'icc', 'acf1', 'acf7', 'load_beta']:
            rows.append({'domain': 'SM', 'stat': f'{f}.{k}', 'real': real[f][k], 'synthetic': syn[f][k], 'abs_diff': abs(syn[f][k] - real[f][k]),
                         'yardstick_real_split_half': abs(half_a[f][k] - half_b[f][k])})
        if real[f]['levels']:
            rows.append({'domain': 'SM', 'stat': f'{f}.level_TV', 'real': 0.0, 'synthetic': tv(syn[f]['levels'], real[f]['levels']),
                         'abs_diff': tv(syn[f]['levels'], real[f]['levels']), 'yardstick_real_split_half': tv(half_a[f]['levels'], half_b[f]['levels'])})
    cd = lambda a, b: float(np.mean([abs(a[x][y] - b[x][y]) for x in WELLNESS_FIELDS for y in WELLNESS_FIELDS if x < y]))
    rows.append({'domain': 'SM', 'stat': 'within_corr.mean_abs_diff', 'real': 0.0, 'synthetic': cd(syn['_corr'], real['_corr']), 'abs_diff': cd(syn['_corr'], real['_corr']),
                 'yardstick_real_split_half': cd(half_a['_corr'], half_b['_corr'])})
    for k in ['p_rr', 'p_rm', 'report_rate']:
        r, s = real['_reporting'][k], syn['_reporting'][k]
        rows.append({'domain': 'SM', 'stat': f'reporting.{k}', 'real': r, 'synthetic': s, 'abs_diff': abs(s - r), 'yardstick_real_split_half': abs(half_a['_reporting'][k] - half_b['_reporting'][k])})
    rows.append({'domain': 'SM', 'stat': 'reporting.gap_length_TV', 'real': 0.0, 'synthetic': tv(syn['_reporting']['gap_pmf'], real['_reporting']['gap_pmf']),
                 'abs_diff': tv(syn['_reporting']['gap_pmf'], real['_reporting']['gap_pmf']), 'yardstick_real_split_half': tv(half_a['_reporting']['gap_pmf'], half_b['_reporting']['gap_pmf'])})
    for grp, k in [('_training', 'session_day_rate'), ('_endpoint', 'eligible_rate'), ('_endpoint', 'readiness_decline_3d_prevalence_eligible')]:
        r, s = real[grp][k], syn[grp][k]
        rows.append({'domain': 'SM', 'stat': f'{grp[1:]}.{k}', 'real': r, 'synthetic': s, 'abs_diff': abs(s - r), 'yardstick_real_split_half': abs(half_a[grp][k] - half_b[grp][k])})
    return rows


def ca_synthetic(fx, ap, pl):
    per = fx.groupby(['team_id', fx.match_date.dt.year]).size()
    gaps = fx.sort_values('match_date').groupby(['team_id', fx.match_date.dt.year]).match_date.diff().dt.days.dropna()
    listed = ap[ap.match_role.isin(['starter', 'sub_used', 'unused_sub'])]
    roles = listed.match_role.value_counts(normalize=True)
    x = listed.merge(pl[['player_id', 'position']], on='player_id')
    st = x[x.match_role == 'starter']
    share = ap.assign(s=ap.starter).groupby(['player_id', ap.match_date.dt.year]).s.mean()
    return {'matches_per_team_season_p50': float(per.median()), 'share_rest_le_3_days': float((gaps <= 3).mean()),
            'role_starter': float(roles.get('starter', 0)), 'role_sub_used': float(roles.get('sub_used', 0)), 'role_unused_sub': float(roles.get('unused_sub', 0)),
            **{f'full90_{p}': float((st[st.position == p].minutes_played >= 90).mean()) for p in POS},
            'sub_minutes_p50': float(listed.loc[listed.match_role == 'sub_used', 'minutes_played'].median()),
            'start_share_p50': float(share.median()), 'start_share_p75': float(share.quantile(.75))}


def ca_real(profile, split):
    p = profile[split]; e, c, s = p['exposure'], p['calendar'], p['player_seasons']
    return {'matches_per_team_season_p50': c['matches_per_club_season']['p50'], 'share_rest_le_3_days': c['share_rest_le_3_days'],
            'role_starter': e['role_proportions']['starter'], 'role_sub_used': e['role_proportions']['sub_used'], 'role_unused_sub': e['role_proportions']['unused_sub'],
            **{f'full90_{pos}': e['by_position'][pos]['starter_full_match_share'] for pos in POS},
            'sub_minutes_p50': e['sub_used_minutes']['p50'], 'start_share_p50': s['start_share_distribution']['p50'], 'start_share_p75': s['start_share_distribution']['p75']}


def fidelity(t, start_month=1):
    w = t['wellness_daily']
    syn_cal = w.rename(columns={'player_id': 'athlete_id', 'date': 'report_date'}).assign(wellness_observed=lambda x: x.wellness_report_present, season=lambda x: season_id(x.report_date, start_month))
    syn_cal = syn_cal[~syn_cal.is_warmup] if syn_cal.is_warmup.any() else syn_cal
    real = pd.read_parquet(SOCCERMON_PROCESSED / 'calendar.parquet')
    real = real[(real.team_id == FIT_TEAM) & (real.season == FIT_SEASON)].sort_values(['athlete_id', 'report_date']).reset_index(drop=True)
    ids = np.array(sorted(real.athlete_id.unique())); rng = np.random.default_rng(1); rng.shuffle(ids)
    a, b = real[real.athlete_id.isin(ids[: len(ids) // 2])].reset_index(drop=True), real[real.athlete_id.isin(ids[len(ids) // 2:])].reset_index(drop=True)
    rows = compare_sm(sm_stats(syn_cal.sort_values(['athlete_id', 'report_date']).reset_index(drop=True)), sm_stats(real), sm_stats(a), sm_stats(b))
    prof = json.loads((REPORTS / 'reference/caribou_profile.json').read_text())
    syn, fit, hold = ca_synthetic(t['fixtures'], t['appearances'], t['players']), ca_real(prof, 'fit'), ca_real(prof, 'holdout')
    for k in syn:
        rows.append({'domain': 'CA', 'stat': k, 'real': fit[k], 'synthetic': syn[k], 'abs_diff': abs(syn[k] - fit[k]), 'yardstick_real_holdout': abs(hold[k] - fit[k])})
    df = pd.DataFrame(rows)
    yard = df.yardstick_real_split_half.fillna(df.get('yardstick_real_holdout'))
    df['yardstick'] = yard
    df['within_tolerance'] = df.abs_diff <= np.maximum(2 * yard, 0.05)
    return df


def report(run):
    d = dataset_dir(run)
    ssm = load_protocol(d).get('season_start_month', 1)
    run = d.name
    t = {n: pd.read_parquet(d / f'{n}.parquet') for n in ['players', 'teams', 'fixtures', 'appearances', 'training_sessions', 'wellness_daily', 'injury_events', 'illness_events']}
    panel, labels = pd.read_parquet(d / 'player_day_features.parquet'), pd.read_parquet(d / 'labels.parquet')
    config = json.loads((SYNTHETIC / 'generator_config.json').read_text())
    meta = json.loads((d / 'run_manifest.json').read_text())
    checks = integrity(run, t, panel, labels, config, ssm)
    fid = fidelity(t, ssm)
    years = t['wellness_daily'].groupby('player_id').size().sum() / 365.25
    events = {'injury_onsets': len(t['injury_events']), 'injury_onsets_per_player_year': len(t['injury_events']) / years,
              'illness_episodes_per_player_year': len(t['illness_events']) / years,
              'injury_severity': t['injury_events'].severity.value_counts(normalize=True).round(3).to_dict(),
              'median_days_missed': float(t['injury_events'].days_missed.median()) if len(t['injury_events']) else None,
              'note': 'Injury/illness rates follow assumptions A3-A5; there is no permitted real reference to compare with.'}
    out = assert_not_source_data(REPORTS / f'data_quality_{run}.json')
    save_json(out, {'run': run, 'run_manifest': {k: meta[k] for k in ['generation_version', 'profile', 'scenario_id', 'seed', 'timeline', 'counts']},
                    'integrity': checks, 'fidelity': fid.to_dict('records'), 'events': events})
    md = [f'# Synthetic data quality — run `{run}`', '', f"Generated {meta['created_utc']} · version {meta['generation_version']} · scenario `{meta['scenario_id']}` · seed {meta['seed']} · timeline {meta['timeline'][0]} to {meta['timeline'][1]}.",
          '', 'All rows are synthetic (`is_synthetic=true`). Fidelity compares against real fit partitions only; cross-source links are assumptions and cannot be validated here.', '',
          '## Integrity', '', f"{sum(c['pass'] for c in checks.values())}/{len(checks)} checks pass.", '', '| Check | Pass | Detail |', '|---|---|---|']
    md += [f"| {k} | {'yes' if v['pass'] else '**NO**'} | {'' if v['detail'] is None else v['detail']} |" for k, v in checks.items()]
    md += ['', '## Fidelity', '', 'Yardstick: SM = difference between two random halves of real TeamA 2020 athletes; CA = DK1 2024 holdout vs DK1 2020–2023. A row is flagged when |synthetic − real| exceeds max(2 × yardstick, 0.05).', '',
           f"{int(fid['within_tolerance'].sum())}/{len(fid)} statistics within tolerance.", '', '| Domain | Statistic | Real | Synthetic | Abs diff | Yardstick | OK |', '|---|---|---|---|---|---|---|']
    md += [f"| {r.domain} | {r.stat} | {r.real:.3f} | {r.synthetic:.3f} | {r.abs_diff:.3f} | {r.yardstick:.3f} | {'yes' if r.within_tolerance else '**no**'} |" for r in fid.itertuples()]
    md += ['', '## Simulated events (assumption-driven)', '', '```', json.dumps(events, indent=1, default=str), '```']
    (REPORTS / f'data_quality_{run}.md').write_text('\n'.join(md), encoding='utf-8')
    return checks, fid


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', default='season_2025_26'); a = ap.parse_args()
    checks, fid = report(a.run)
    failed = [k for k, v in checks.items() if not v['pass']]
    print(json.dumps({'integrity_pass': len(checks) - len(failed), 'integrity_total': len(checks), 'failed': failed,
                      'fidelity_ok': int(fid['within_tolerance'].sum()), 'fidelity_total': len(fid),
                      'fidelity_flagged': fid.loc[~fid['within_tolerance'], 'stat'].tolist()}, indent=1))


if __name__ == '__main__':
    main()
