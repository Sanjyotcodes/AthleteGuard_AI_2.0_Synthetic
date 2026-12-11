"""Dataset-agnostic scoring with locked model bundles (readiness + injury).

Readiness reproduces ml.predict.Predictor.predict_many exactly (same quality gate, calibrated probability, MAPIE
set, status policy and reason codes) but vectorised, so a whole squad or season scores in milliseconds.
Injury: calibrated logistic regression with training-range capping; explanations are exact log-odds contributions.
Bundles live in <dataset>/models/ and are hash-checked against the dataset files they were trained on.
"""
import hashlib
import json
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import xgboost

from ml.explain import explain as shap_explain
from ml.feature_engineering import FEATURES as READINESS_FEATURES
from ml.predict import LIMITATIONS as READINESS_LIMITATIONS
from ml.uncertainty import class_sets, status as readiness_status

PACKAGES = ['numpy', 'pandas', 'scikit-learn', 'xgboost', 'shap', 'mapie', 'joblib']
INJURY_LIMITATIONS = ['Experimental injury-onset score. In the synthetic demo, injuries follow assumed hazards, so this score reflects the simulator.',
                      'Not a diagnosis, medical clearance, playing-time recommendation or injury-prevention guarantee.',
                      '"Typical" does not mean the athlete is safe.']


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def installed_versions():
    return {p: (xgboost.__version__ if p == 'xgboost' else version(p)) for p in PACKAGES}


def quality_frame(f):
    """Vectorised ml.feature_engineering.quality: returns quality fields and ordered reason lists."""
    count = f.readiness_count_28d.fillna(0).astype(int)
    n7 = f.readiness_count_7d.fillna(0).astype(int)
    age = f.readiness_age
    sd = f.readiness_std_28d
    flags = [('insufficient_history', count < 14), ('low_reporting_adherence', n7 < 5),
             ('stale_or_missing_report', age.isna() | (age > 2)), ('baseline_variance_unavailable', sd.isna() | (sd <= 0))]
    reasons = [[] for _ in range(len(f))]
    for name, mask in flags:
        for i in np.flatnonzero(mask.to_numpy()):
            reasons[i].append(name)
    return count.to_numpy(), (n7 / 7).to_numpy(), age.to_numpy(), reasons


class Models:
    def __init__(self, dataset_dir):
        self.dir = Path(dataset_dir); self.mdir = self.dir / 'models'
        self.readiness = self.injury = None; self.errors = {}
        for kind in ['readiness', 'injury']:
            try:
                m = json.loads((self.mdir / f'{kind}_manifest.json').read_text())
                if digest(self.mdir / f'{kind}_bundle.joblib') != m['bundle_sha256']: raise ValueError('model_hash_mismatch')
                for f, key in [('player_day_features.parquet', 'features_sha256'), ('labels.parquet', 'labels_sha256'), ('dataset_protocol.json', 'protocol_sha256')]:
                    if digest(self.dir / f) != m[key]: raise ValueError(f'locked_input_mismatch:{key}')
                if m['versions'] != installed_versions(): raise ValueError('dependency_version_mismatch')
                b = joblib.load(self.mdir / f'{kind}_bundle.joblib')
                setattr(self, kind, (b, m))
            except FileNotFoundError:
                self.errors[kind] = 'model_not_trained'
            except Exception as exc:  # noqa: BLE001 - reported to the API as MODEL_UNAVAILABLE reason
                self.errors[kind] = str(exc)

    # ---------------------------------------------------------------- readiness
    def readiness_frame(self, f, mode='historical_replay'):
        """One dict per row in the exact ml.predict.Predictor.predict_many format (no explanations)."""
        count, adh, age, reasons = quality_frame(f)
        b, m = self.readiness if self.readiness else (None, None)
        out = []
        for i in range(len(f)):
            out.append({'athlete_id': f.player_id.iloc[i], 'as_of': pd.Timestamp(f.date.iloc[i]).isoformat(), 'mode': mode, 'endpoint': 'readiness_decline_3d',
                        'model_version': m['model_version'] if m else None, 'probability': None, 'probability_kind': 'unavailable', 'conformal_set': None,
                        'nominal_coverage': m['nominal_coverage'] if m else None, 'status': 'INSUFFICIENT_DATA',
                        'quality': {'baseline_observations': int(count[i]), 'wellness_adherence_7d': float(adh[i]), 'last_report_age_days': None if pd.isna(age[i]) else float(age[i])},
                        'reasons': list(reasons[i]), 'explanation': None, 'limitations': READINESS_LIMITATIONS, 'thresholds': m['thresholds'] if m else None})
        ok = np.array([not r for r in reasons])
        if not ok.any():
            return out
        if b is None:
            for i in np.flatnonzero(ok):
                out[i].update(status='MODEL_UNAVAILABLE', reasons=[self.errors.get('readiness', 'model_unavailable')])
            return out
        x = f[READINESS_FEATURES][ok]
        p = b['calibrated'].predict_proba(x)[:, 1]
        sets = class_sets(b['conformal'], x)
        for n, i in enumerate(np.flatnonzero(ok)):
            labels = [lab for lab, inc in zip(['no_decline', 'decline'], sets[n]) if inc]
            o = out[i]
            o.update(probability=float(p[n]), probability_kind='calibrated', conformal_set=labels,
                     status=readiness_status(float(p[n]), labels, True, True, **b['thresholds']))
            if len(labels) != 1:
                o['reasons'].append('ambiguous_conformal_set' if labels else 'empty_conformal_set')
        return out

    def readiness_explain(self, row):
        if not self.readiness:
            return None
        b, _ = self.readiness
        return shap_explain(b['base'], b['explainer'], pd.DataFrame([row[READINESS_FEATURES].astype(float)]))

    def feature_ranges(self):
        return self.readiness[0]['feature_ranges'] if self.readiness else {}

    # ---------------------------------------------------------------- injury
    def injury_frame(self, f, statuses):
        """statuses: availability known at the cutoff (previous day's recorded status) per row."""
        n = len(f); b, m = self.injury if self.injury else (None, None)
        res = [{'endpoint': 'new_injury_onset_7d', 'probability': None, 'probability_kind': 'unavailable', 'status': 'NOT_SCORED',
                'model_version': m['model_version'] if m else None, 'reasons': [], 'capped_features': [],
                'threshold_elevated': b['threshold_elevated'] if b else None, 'typical_probability': b['train_prevalence'] if b else None,
                'limitations': INJURY_LIMITATIONS} for _ in range(n)]
        statuses = np.asarray(statuses)
        hist = f.history_length_days.fillna(0).to_numpy()
        ok = (statuses == 'available') & (hist >= 28)
        for i in np.flatnonzero(~ok):
            res[i]['reasons'] = [f'currently_{statuses[i]}'] if statuses[i] != 'available' else ['insufficient_history']
        if b is None:
            for i in np.flatnonzero(ok):
                res[i].update(status='MODEL_UNAVAILABLE', reasons=[self.errors.get('injury', 'model_unavailable')])
            return res
        if ok.any():
            x = f[b['features']][ok].astype(float)
            p = b['calibrated'].predict_proba(x)[:, 1]
            clip = b['base'].named_steps['clip']
            lo, hi = clip.lo_, clip.hi_
            xv = x.to_numpy()
            out_rng = (~np.isnan(xv)) & ((xv < lo) | (xv > hi))
            for n_, i in enumerate(np.flatnonzero(ok)):
                capped = [b['features'][j] for j in np.flatnonzero(out_rng[n_])]
                res[i].update(probability=float(p[n_]), probability_kind='calibrated', capped_features=capped,
                              status='ELEVATED' if p[n_] >= b['threshold_elevated'] else 'TYPICAL',
                              reasons=[f'inputs_capped_at_training_range: {", ".join(capped)}'] if capped else [])
        return res

    def injury_explain(self, row):
        if not self.injury:
            return None
        b, _ = self.injury
        pipe = b['base']; x = pd.DataFrame([row[b['features']].astype(float)])
        z = pipe[:-1].transform(x)[0]; lr = pipe[-1]
        contrib = lr.coef_[0] * z; logit = float(lr.intercept_[0] + contrib.sum())
        names = pipe[:-1].get_feature_names_out()
        items = []
        for name, c in zip(names, contrib):
            orig = str(name).replace('missingindicator_', '')
            val = float(pd.isna(row.get(orig))) if str(name).startswith('missingindicator_') else row.get(orig)
            items.append({'feature': str(name), 'label': str(name).replace('_', ' '), 'value': None if val is None or pd.isna(val) else float(val),
                          'baseline': None, 'contribution': float(c), 'category': category(str(name))})
        items.sort(key=lambda a: abs(a['contribution']), reverse=True)
        return {'output_unit': 'raw log-odds', 'base_value': float(lr.intercept_[0]), 'model_output': logit, 'features': items,
                'reconstruction_error': 0.0, 'note': 'Exact additive logistic-regression decomposition of the base model; calibration is a separate transformation. Associations are not causes.'}


def category(name):
    if 'missingindicator' in name or 'count' in name or 'observed' in name or name.endswith('_age') or 'missing' in name:
        return 'data_quality'
    if any(k in name for k in ['minutes', 'matches', 'starts', 'fixtures', 'days_since_last_match', 'match_']):
        return 'potentially_modifiable'
    if 'latest' in name or 'load' in name or 'acwr' in name:
        return 'potentially_modifiable'
    if name.startswith('position_') or name == 'age':
        return 'context'
    return 'historical'
