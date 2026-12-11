"""Train, lock and evaluate the model bundles for ANY dataset in the canonical format.

Readiness (3-day decline): a frozen protocol, parameterised by <dataset>/dataset_protocol.json —
  candidate LR / XGBoost on purged development folds (prefer LR within 0.01 AUROC), sigmoid calibration on a separate
  block, MAPIE LAC 90% conformal sets on another block, Alert/Watch policy chosen on a third block, SHAP background
  from fit rows only. The bundle and manifest are written BEFORE held-out evaluation.
Injury onset (7 days): logistic regression with training-range capping, sigmoid calibration, and an "Elevated"
  threshold at a fixed quantile of calibrated development-policy scores.
Evaluation: temporal holdout (development teams, later dates) and external holdout (teams never used in development),
  in the JSON shape the Model lab renders.

Run: python -m synth.train_bundle --run season_2025_26 [--sensitivity run1 run2 ...]
"""
import argparse
import json
import platform

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score

from ml.baselines import acwr_rule
from ml.calibrate import calibrate
from ml.common import save_json
from ml.evaluation_metrics import probability_metrics, decisions_metrics, cluster_bootstrap
from ml.explain import make_explainer, explain
from ml.feature_engineering import FEATURES, POPULATION_FEATURES
from ml.train import pipeline, check_block
from ml.uncertainty import conformalize, class_sets
from synth.features import dataset_dir, load_protocol, MATCH_FEATURES, INJURY_FEATURES
from synth.modeling import synthetic_pipeline
from synth.scoring import Models, digest, installed_versions
from synth.common import assert_not_source_data

POSITIONS = ['Goalkeeper', 'Defender', 'Midfield', 'Attack']
INJURY_FEATURES_MODEL = MATCH_FEATURES + INJURY_FEATURES + ['age', 'readiness_latest', 'readiness_mean_7d', 'readiness_z', 'readiness_count_7d',
                                                            'fatigue_burden_latest', 'sleep_duration_hours_mean_7d', 'load_sum_7d', 'load_sum_28d',
                                                            'acwr_coupled', 'load_observed_7d'] + [f'position_{p}' for p in POSITIONS]
TARGETS = {'temporal_auroc': .7, 'calibration_slope': [.8, 1.2], 'maximum_cross_team_auroc_drop': .05, 'sensitivity': .7,
           'alerts_per_athlete_week': 1, 'conformal_nominal_coverage': .9, 'shap_top5_overlap': .6}


def load(d):
    p = pd.read_parquet(d / 'player_day_features.parquet')
    lab = pd.read_parquet(d / 'labels.parquet')[['player_id', 'date', 'readiness_decline_3d', 'new_injury_onset_7d', 'unavailable_at_t']]
    p = p.merge(lab, on=['player_id', 'date'], validate='one_to_one')
    for pos in POSITIONS:
        p[f'position_{pos}'] = (p.position == pos).astype(float)
    # shared metric helpers expect athlete_id / as_of / label.
    p = p.rename(columns={'player_id': 'athlete_id', 'date': 'as_of'})
    p['eligible'] = p.eligible.fillna(False).astype(bool)
    return p[~p.is_warmup].copy()


def between(df, a, b):
    return df[df.as_of.between(pd.Timestamp(a), pd.Timestamp(b))]


def cohorts(p, proto):
    dev, ext = set(proto['development_teams']), set(proto['external_teams'])
    t0 = pd.Timestamp(proto['temporal_holdout_from'])
    return {f"Temporal holdout · development teams · from {proto['temporal_holdout_from']}": p[p.team_id.isin(dev) & (p.as_of >= t0)],
            'External holdout · unseen teams · full season': p[p.team_id.isin(ext)]}


# ---------------------------------------------------------------- readiness
def train_readiness(p, proto):
    devp = p[p.team_id.isin(proto['development_teams']) & (p.as_of <= pd.Timestamp(proto['policy'][1]))]
    d = devp[devp.eligible & devp.readiness_decline_3d.notna()].copy(); d['label'] = d.readiness_decline_3d.astype(int)
    comparisons = []
    for family in ['logistic', 'xgboost']:
        for scope, cols in [('population', POPULATION_FEATURES), ('personalized', FEATURES)]:
            res = []
            for end, start, stop in proto['selection_folds']:
                fit = d[d.as_of <= pd.Timestamp(end)]; val = between(d, start, stop)
                check_block(fit, 'fit'); check_block(val, 'validation')
                m = pipeline(family).fit(fit[cols], fit.label); pr = m.predict_proba(val[cols])[:, 1]
                r = probability_metrics(val.label, pr); r.update(fit_end=end, validation_start=start, validation_end=stop, n_athletes=int(val.athlete_id.nunique())); res.append(r)
            comparisons.append({'model': family, 'features': scope, 'mean_auroc': float(np.mean([x['auroc'] for x in res])),
                                'mean_ap': float(np.mean([x['average_precision'] for x in res])), 'mean_brier': float(np.mean([x['brier'] for x in res])), 'folds': res})
    cand = [x for x in comparisons if x['features'] == 'personalized']
    best = max(cand, key=lambda x: (x['mean_auroc'], x['mean_ap'], -x['mean_brier']))
    lr = next(x for x in cand if x['model'] == 'logistic')
    if lr['mean_auroc'] >= best['mean_auroc'] - .01:
        best = lr
    fit = d[d.as_of <= pd.Timestamp(proto['fit_end'])]; cal = between(d, *proto['calibration']); conf = between(d, *proto['conformalization']); pol = between(d, *proto['policy'])
    for n, b in [('fit', fit), ('calibration', cal), ('conformalization', conf), ('policy', pol)]:
        check_block(b, n)
    base = pipeline(best['model']).fit(fit[FEATURES], fit.label)
    calibrated = calibrate(base, cal[FEATURES], cal.label)
    conformal = conformalize(calibrated, conf[FEATURES], conf.label)
    policy_all = between(devp[devp.eligible], *proto['policy']).copy(); policy_all['label'] = policy_all.readiness_decline_3d
    pr = calibrated.predict_proba(policy_all[FEATURES])[:, 1]; sets = class_sets(conformal, policy_all[FEATURES])
    known = policy_all.label.notna().to_numpy(); singleton = sets[:, 1] & ~sets[:, 0]
    options = []
    for th in np.linspace(.1, .95, 86):
        alert = (pr >= th) & singleton
        meas = decisions_metrics(policy_all.loc[known], policy_all.loc[known, 'label'].astype(int), alert[known])
        burden = decisions_metrics(policy_all, np.zeros(len(policy_all), dtype=int), alert)
        meas.update(alerts_per_athlete_week=burden['alerts_per_athlete_week'], new_alert_episodes=burden['new_alert_episodes'], threshold=float(th)); options.append(meas)
    feasible = [x for x in options if (x['sensitivity'] or 0) >= .7 and x['alerts_per_athlete_week'] <= 1]
    chosen = max(feasible, key=lambda x: (x['precision'] or 0, x['threshold'])) if feasible else \
        max([x for x in options if x['alerts_per_athlete_week'] <= 1] or options, key=lambda x: (x['sensitivity'] or 0, x['precision'] or 0, x['threshold']))
    background = fit[FEATURES].sample(min(100, len(fit)), random_state=42)
    explainer = make_explainer(base, background); check = explain(base, explainer, cal[FEATURES].iloc[[0]])
    bundle = {'base': base, 'calibrated': calibrated, 'conformal': conformal, 'explainer': explainer, 'features': FEATURES, 'background': background,
              'train_prevalence': float(fit.label.mean()), 'thresholds': {'alert': chosen['threshold'], 'watch': chosen['threshold'] / 2},
              'feature_ranges': {c: [float(fit[c].min()), float(fit[c].max())] for c in FEATURES}}
    blocks = {n: {'n': len(b), 'athletes': int(b.athlete_id.nunique()), 'events': int(b.label.sum()), 'start': b.as_of.min().date().isoformat(), 'end': b.as_of.max().date().isoformat()}
              for n, b in [('fit', fit), ('calibration', cal), ('conformalization', conf), ('policy', pol)]}
    dev_report = {'comparisons': comparisons, 'champion': best, 'blocks': blocks, 'policy': chosen, 'policy_target_feasible': bool(feasible),
                  'shap_reconstruction_error': check['reconstruction_error'], 'targets': {'sensitivity': .7, 'alerts_per_athlete_week': 1},
                  'calibration_comparison': {'raw': probability_metrics(pol.label, base.predict_proba(pol[FEATURES])[:, 1]),
                                             'calibrated': probability_metrics(pol.label, calibrated.predict_proba(pol[FEATURES])[:, 1])}}
    return bundle, best['model'], dev_report


# ---------------------------------------------------------------- injury
def train_injury(p, proto):
    devp = p[p.team_id.isin(proto['development_teams'])]
    d = devp[devp.new_injury_onset_7d.notna()].copy(); d['label'] = d.new_injury_onset_7d.astype(int)
    fit = d[d.as_of <= pd.Timestamp(proto['fit_end'])]; cal = between(d, *proto['calibration']); pol = between(d, *proto['policy'])
    for n, b in [('fit', fit), ('calibration', cal), ('policy', pol)]:
        check_block(b, n)
    base = synthetic_pipeline('logistic').fit(fit[INJURY_FEATURES_MODEL], fit.label)
    calibrated = calibrate(base, cal[INJURY_FEATURES_MODEL], cal.label)
    pp = calibrated.predict_proba(pol[INJURY_FEATURES_MODEL])[:, 1]
    # "Elevated" threshold: pre-registered rule = fixed quantile of calibrated scores in the development policy block.
    # (A calibration-block variant was tried on 2026-12-06 and reverted: choosing between them after seeing holdout
    # elevated shares would be tuning on the holdout. Scores drift up over a season as injury histories accumulate.)
    q = proto.get('injury_elevated_quantile', .9)
    bundle = {'base': base, 'calibrated': calibrated, 'features': INJURY_FEATURES_MODEL, 'train_prevalence': float(fit.label.mean()),
              'threshold_elevated': float(np.quantile(pp, q)), 'elevated_quantile': q, 'threshold_block': 'policy'}
    dev = {'blocks': {n: {'n': len(b), 'events': int(b.label.sum()), 'start': b.as_of.min().date().isoformat(), 'end': b.as_of.max().date().isoformat()}
                      for n, b in [('fit', fit), ('calibration', cal), ('policy', pol)]},
           'policy_block': probability_metrics(pol.label, pp)}
    return bundle, dev


# ---------------------------------------------------------------- lock + evaluate
def lock(d, kind, bundle, extra):
    mdir = assert_not_source_data(d / 'models'); mdir.mkdir(exist_ok=True)
    path = mdir / f'{kind}_bundle.joblib'; joblib.dump(bundle, path)
    manifest = {'model_version': f'ag-{kind[:3]}-' + digest(path)[:12], 'kind': kind, 'bundle_sha256': digest(path),
                'features_sha256': digest(d / 'player_day_features.parquet'), 'labels_sha256': digest(d / 'labels.parquet'),
                'protocol_sha256': digest(d / 'dataset_protocol.json'), 'versions': installed_versions(), 'python': platform.python_version(),
                'features': bundle['features'], 'locked_before_test_evaluation': True, 'training_background_only': True, **extra}
    save_json(mdir / f'{kind}_manifest.json', manifest)
    return manifest


def evaluate_readiness(models, p, proto):
    b, m = models.readiness
    reports = {}
    for name, whole in cohorts(p, proto).items():
        eligible = whole[whole.eligible].rename(columns={'athlete_id': 'player_id', 'as_of': 'date'})
        preds = models.readiness_frame(eligible)
        eligible = eligible.rename(columns={'player_id': 'athlete_id', 'date': 'as_of'})
        mask = eligible.readiness_decline_3d.notna().to_numpy(); known = eligible[mask].copy(); y = known.readiness_decline_3d.astype(int).to_numpy()
        pr = np.array([r['probability'] for r in preds], dtype=float); sets = [r['conformal_set'] for r in preds]; alert = np.array([r['status'] == 'ALERT' for r in preds])
        res = probability_metrics(y, pr[mask])
        res.update(available=True, athletes=int(known.athlete_id.nunique()), whole_population_rows=len(whole), whole_population_athletes=int(whole.athlete_id.nunique()),
                   quality_eligible_rows=len(eligible), scored_observed_outcome_rows=len(known), unknown_outcome_scored_rows=int((~mask).sum()),
                   abstained_rows=int((~whole.eligible).sum()), abstention_rate=float((~whole.eligible).mean()), unknown_outcome_rows=int(whole.readiness_decline_3d.isna().sum()))
        res.update(decisions_metrics(known, y, alert[mask]))
        burden = decisions_metrics(eligible, np.zeros(len(eligible), dtype=int), alert)
        res.update(new_alert_episodes=burden['new_alert_episodes'], alerts_per_athlete_week=burden['alerts_per_athlete_week'], monitored_athlete_weeks=len(eligible) / 7, daily_alert_rate=float(alert.mean()))
        ks = [s for s, k in zip(sets, mask) if k]
        res['uncertainty'] = {'nominal_coverage': .9, 'observed_coverage': float(np.mean([('decline' if l else 'no_decline') in s for l, s in zip(y, ks)])),
                              'mean_set_size': float(np.mean([len(s) for s in ks])), 'n': len(ks), 'both_fraction': float(np.mean([len(s) == 2 for s in ks])),
                              'empty_fraction': float(np.mean([not s for s in ks]))}
        res['cluster_bootstrap'] = cluster_bootstrap(known, y, pr[mask], 200)
        latest = -known.readiness_latest.to_numpy(); ratio = acwr_rule(known); valid = np.isfinite(ratio)
        res['baselines'] = {'prevalence': probability_metrics(y, np.full(len(y), b['train_prevalence'])),
                            'latest_readiness': {'n': len(y), 'auroc': float(roc_auc_score(y, latest)), 'average_precision': float(average_precision_score(y, latest)),
                                                 'kind': 'ranking score: negative latest readiness; not a calibrated probability'},
                            'acwr_coupled_1_5': {'n': int(valid.sum()), 'coverage': float(valid.mean()), 'metrics': decisions_metrics(known.loc[valid], y[valid], ratio[valid].astype(bool)) if valid.any() else None,
                                                 'kind': 'exploratory hard rule, not clinical threshold'},
                            'uncalibrated_champion': probability_metrics(y, b['base'].predict_proba(known[FEATURES])[:, 1])}
        reports[name] = res
    return reports


def evaluate_injury(models, p, proto):
    b, m = models.injury
    reports = {}
    for name, whole in cohorts(p, proto).items():
        rows = whole[whole.new_injury_onset_7d.notna()]
        y = rows.new_injury_onset_7d.astype(int).to_numpy()
        pr = b['calibrated'].predict_proba(rows[b['features']])[:, 1]
        res = probability_metrics(y, pr)
        elevated = pr >= b['threshold_elevated']
        res.update(athletes=int(rows.athlete_id.nunique()), elevated_share=float(elevated.mean()),
                   elevated_sensitivity=float(elevated[y == 1].mean()) if (y == 1).any() else None,
                   elevated_precision=float(y[elevated].mean()) if elevated.any() else None,
                   cluster_bootstrap=cluster_bootstrap(rows, y, pr, 200),
                   baselines={'prevalence': probability_metrics(y, np.full(len(y), b['train_prevalence'])),
                              'prior_injury_count_rank': {'auroc': float(roc_auc_score(y, rows.prior_injury_count.fillna(0)))}})
        reports[name] = res
    return reports


def injury_auroc_only(run, proto_override=None):
    d = dataset_dir(run); proto = proto_override or load_protocol(d); p = load(d)
    bundle, _ = train_injury(p, proto)
    out = {}
    for name, whole in cohorts(p, proto).items():
        rows = whole[whole.new_injury_onset_7d.notna()]
        y = rows.new_injury_onset_7d.astype(int).to_numpy(); pr = bundle['calibrated'].predict_proba(rows[bundle['features']])[:, 1]
        out[name] = {'auroc': float(roc_auc_score(y, pr)), 'prevalence': float(y.mean()), 'n': len(y)}
    return out


def run(name, sensitivity=()):
    d = dataset_dir(name); proto = load_protocol(d); p = load(d)
    rb, champion, rdev = train_readiness(p, proto)
    rman = lock(d, 'readiness', rb, {'champion': champion, 'positive_class': 1, 'class_order': [0, 1], 'thresholds': rb['thresholds'], 'nominal_coverage': .9,
                                     'calibrated': True, 'quality_gate': {'baseline_min': 14, 'reporting_min_7d': 5, 'max_age_days': 2, 'nonzero_baseline_sd': True},
                                     'baseline_prevalence': rb['train_prevalence']})
    ib, idev = train_injury(p, proto)
    iman = lock(d, 'injury', ib, {'champion': 'logistic', 'threshold_elevated': ib['threshold_elevated'], 'elevated_quantile': ib['elevated_quantile'],
                                  'calibrated': True, 'baseline_prevalence': ib['train_prevalence']})
    models = Models(d)
    if models.errors:
        raise SystemExit(f'locked models failed to load: {models.errors}')
    meta = json.loads((d / 'run_manifest.json').read_text()) if (d / 'run_manifest.json').exists() else {}
    synthetic = meta.get('source_type') == 'synthetic'
    sens = {r: injury_auroc_only(r, proto) for r in sensitivity}
    report = {'available': True, 'dataset': d.name, 'source_type': meta.get('source_type', 'real'), 'model_version': rman['model_version'], 'model_manifest': rman,
              'cohorts': evaluate_readiness(models, p, proto), 'development': rdev, 'targets': TARGETS,
              'target_alert_policy_feasible_on_development': rdev['policy_target_feasible'], 'missingness_stress': None,
              'injury': {'model_version': iman['model_version'], 'manifest': iman, 'development': idev, 'cohorts': evaluate_injury(models, p, proto),
                         'assumption_sensitivity': sens},
              'pending': ['Validation on real club data (no real athlete has been scored by these models)', 'Per-player calibration', '1000-replicate bootstrap',
                          'SHAP stability across refits', 'Missing-report stress test for this dataset'],
              'limitations': (['All athletes, matches, wellness reports and injuries are simulated. These results describe the simulator, not real-world accuracy.',
                               'Injury outcomes follow assumed hazards (no licensed injury-history source); the injury model learns those assumptions.',
                               'Wellness patterns are fitted to SoccerMon TeamA 2020; match patterns to men\'s Danish Superliga 2020-2023 (domain-shifted).']
                              if synthetic else ['Results describe this dataset only; re-validate before any operational use.']) +
                             ['Repeated athlete-days and distribution shift limit conformal guarantees.', 'Targets are research aspirations, not achieved-performance claims.']}
    save_json(assert_not_source_data(d / 'metrics.json'), report)
    return report


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', default='season_2025_26'); ap.add_argument('--sensitivity', nargs='*', default=[])
    a = ap.parse_args(); r = run(a.run, a.sensitivity)
    print(json.dumps({'readiness_champion': r['model_manifest']['champion'], 'thresholds': r['model_manifest']['thresholds'],
                      'readiness': {k: {m: round(v[m], 3) if isinstance(v[m], float) else v[m] for m in ['auroc', 'average_precision', 'brier', 'n', 'abstention_rate', 'new_alert_episodes']} for k, v in r['cohorts'].items()},
                      'injury': {k: {m: round(v[m], 3) for m in ['auroc', 'average_precision', 'prevalence', 'elevated_share']} for k, v in r['injury']['cohorts'].items()},
                      'injury_threshold_elevated': round(r['injury']['manifest']['threshold_elevated'], 4), 'sensitivity': r['injury']['assumption_sensitivity']}, indent=1))


if __name__ == '__main__':
    main()
