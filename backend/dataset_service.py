"""Dataset-agnostic service behind the /api/v1 contract (squad, athletes, check-in, review queue, replay, metrics).

Serves any dataset folder in the canonical format (the synthetic 2025/26 season by default, or club data converted by
synth.ingest) with that dataset's own locked model bundles. Responses keep one JSON contract so every page works
unchanged, plus player names, positions, availability and the injury-onset score.
Past-only rule: everything shown for a cutoff t uses records dated before t; future outcomes appear only through the
explicit replay reveal endpoint. Scenario/what-if edits run on in-memory copies and never modify the dataset.
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import HTTPException

from backend.database import Database, now
from ml.common import clean, ROOT
from ml.endpoints import build_labels
from ml.feature_engineering import FEATURES
from synth.features import player_features_as_of, wellness_calendar, season_id
from synth.ingest import CONTRACT
from synth.scoring import Models

POSITIONS = ['Goalkeeper', 'Defender', 'Midfield', 'Attack']
ROLE_MAP = {'Goalkeeper': ['GK'], 'Centre-Back': ['CB'], 'Left-Back': ['FB', 'WB'], 'Right-Back': ['FB', 'WB'], 'Defensive Midfield': ['DM', 'CM'],
            'Central Midfield': ['CM'], 'Attacking Midfield': ['AM', 'CM'], 'Left Midfield': ['W', 'CM'], 'Right Midfield': ['W', 'CM'],
            'Left Winger': ['W'], 'Right Winger': ['W'], 'Centre-Forward': ['ST'], 'Second Striker': ['ST', 'AM']}
POS_ROLE = {'Goalkeeper': ['GK'], 'Defender': ['CB', 'FB'], 'Midfield': ['CM'], 'Attack': ['ST', 'W']}
WELL = ['readiness', 'fatigue', 'fatigue_burden', 'sleep_quality', 'sleep_duration_hours', 'soreness', 'stress', 'mood']


def _ts(x):
    return pd.Timestamp(x).normalize()


class DatasetService:
    def __init__(self, dataset_dir, db_path):
        self.dir = Path(dataset_dir)
        if not (self.dir / 'player_day_features.parquet').exists():
            raise FileNotFoundError(f'Dataset not built: {self.dir}. Run synth.features and synth.train_bundle for it.')
        self.name = self.dir.name
        t = {n: pd.read_parquet(self.dir / f'{n}.parquet') for n in ['players', 'teams', 'fixtures', 'appearances', 'wellness_daily', 'injury_events', 'illness_events']}
        self.players, self.teams, self.fixtures, self.appearances = t['players'], t['teams'], t['fixtures'], t['appearances']
        self.wellness, self.injuries, self.illness = t['wellness_daily'], t['injury_events'], t['illness_events']
        self.panel = pd.read_parquet(self.dir / 'player_day_features.parquet')
        for p in POSITIONS:
            self.panel[f'position_{p}'] = (self.panel.position == p).astype(float)
        self.panel['eligible'] = self.panel.eligible.fillna(False).astype(bool)
        self.panel_idx = self.panel.set_index(['player_id', 'date']).sort_index()
        self.protocol = json.loads((self.dir / 'dataset_protocol.json').read_text())
        self.meta = json.loads((self.dir / 'run_manifest.json').read_text())
        self.ssm = self.protocol.get('season_start_month', 1)
        self.source_type = self.meta.get('source_type', 'real')
        self.models = Models(self.dir)
        self.db = Database(Path(db_path))
        self.metrics_report = json.loads((self.dir / 'metrics.json').read_text()) if (self.dir / 'metrics.json').exists() else None
        self.status_idx = self.wellness.set_index(['player_id', 'date']).availability_status.sort_index()
        self.dates = sorted(self.wellness.date.unique())
        self.first_date, self.last_date = pd.Timestamp(self.dates[0]), pd.Timestamp(self.dates[-1])
        self.player_ids = set(self.players.player_id)
        self.team_ids = list(self.teams.team_id)
        self.roster = self._roster()
        self.tables = {'players': self.players, 'fixtures': self.fixtures, 'appearances': self.appearances, 'injury_events': self.injuries,
                       'season_start_month': self.ssm}
        self.wellness_by_player = {k: g for k, g in self.wellness.groupby('player_id')}
        # Attributes used by main.py helpers.
        self.calendar = self.wellness
        self.predictor = None

    # ------------------------------------------------------------------ identity
    def _roster(self):
        order = {p: i for i, p in enumerate(POSITIONS)}
        rows = []
        for team, g in self.players.groupby('team_id'):
            g = g.assign(_o=g.position.map(order)).sort_values(['_o', 'player_id'])
            for n, r in enumerate(g.itertuples(), start=1):
                sub = getattr(r, 'sub_position', None)
                roles = ROLE_MAP.get(sub) if isinstance(sub, str) else None
                rows.append({'athlete_id': r.player_id, 'name': r.player_name, 'team_id': r.team_id, 'team_name': r.team_name, 'position': r.position,
                             'sub_position': sub if isinstance(sub, str) else None, 'role_codes': roles or POS_ROLE[r.position], 'shirt_number': n,
                             'preferred_foot': getattr(r, 'preferred_foot', None), 'height_cm': clean(getattr(r, 'height_cm', None)),
                             'date_of_birth': str(pd.Timestamp(r.date_of_birth).date()) if pd.notna(getattr(r, 'date_of_birth', None)) else None})
        return rows

    def require_athlete(self, aid):
        if aid not in self.player_ids:
            raise HTTPException(404, {'code': 'ATHLETE_NOT_FOUND'})

    def require_team(self, team):
        if team not in self.team_ids:
            raise HTTPException(404, {'code': 'TEAM_NOT_FOUND'})

    def require_date(self, t):
        if not (self.first_date <= t <= self.last_date + pd.Timedelta(days=1)):
            raise HTTPException(422, {'code': 'AS_OF_OUTSIDE_DATASET', 'min': str(self.first_date.date()), 'max': str(self.last_date.date())})

    def cohort(self, team, t):
        if team in self.protocol.get('external_teams', []):
            return 'held_out_external'
        return 'held_out_temporal' if t >= pd.Timestamp(self.protocol['temporal_holdout_from']) else 'development'

    def known_status(self, aid, t):
        """Availability known at the morning cutoff = last recorded status (previous day)."""
        return self.status_idx.get((aid, t - pd.Timedelta(days=1)), 'unknown')

    # ------------------------------------------------------------------ scoring helpers
    def rows_at(self, ids, t):
        idx = pd.MultiIndex.from_arrays([list(ids), [t] * len(ids)])
        f = self.panel_idx.reindex(idx).reset_index()
        f.columns = ['player_id', 'date'] + list(f.columns[2:])
        return f

    def _score(self, f, statuses, mode='historical_replay'):
        r = self.models.readiness_frame(f, mode)
        i = self.models.injury_frame(f, statuses)
        return r, i

    def _snapshot(self, pred, row):
        h = hashlib.sha256(json.dumps(clean({k: row.get(k) for k in FEATURES}), sort_keys=True).encode()).hexdigest()
        return self.db.snapshot(pred, h)

    def _rowdict(self, f, k):
        return f.iloc[k]

    # ------------------------------------------------------------------ endpoints
    def health(self):
        m = self.models.readiness[1] if self.models.readiness else None
        return {'app_version': '2.0.0', 'dataset_ready': True, 'model_ready': self.models.readiness is not None, 'model_version': m['model_version'] if m else None,
                'model_error': self.models.errors.get('readiness'), 'injury_model_ready': self.models.injury is not None,
                'mode': 'local_research_prototype', 'dataset': self.name, 'source_type': self.source_type}

    def dataset(self):
        w = self.wellness
        reported = w[w.wellness_report_present]
        cohorts = []
        for team, g in w.groupby('team_id'):
            cohorts.append({'team_id': team, 'team_name': self.teams.set_index('team_id').team_name[team], 'season': self.protocol.get('season_label') or self.meta.get('season_label'),
                            'athletes': int(g.player_id.nunique()), 'rows': len(g), 'readiness_observations': int(g.readiness.notna().sum()),
                            'cohort': 'external holdout' if team in self.protocol.get('external_teams', []) else 'development teams'})
        quality = None
        q = ROOT / 'reports' / f'data_quality_{self.name}.json'
        if q.exists():
            qd = json.loads(q.read_text()); fid = pd.DataFrame(qd['fidelity'])
            quality = {'integrity_pass': sum(c['pass'] for c in qd['integrity'].values()), 'integrity_total': len(qd['integrity']),
                       'fidelity_within_tolerance': int(fid.within_tolerance.sum()), 'fidelity_total': len(fid),
                       'flagged': fid.loc[~fid.within_tolerance, ['domain', 'stat', 'real', 'synthetic', 'yardstick']].to_dict('records'), 'events': qd['events']}
        sources = json.loads((ROOT / 'data/synthetic/source_manifest.json').read_text())['sources'] if self.source_type == 'synthetic' else []
        config = json.loads((ROOT / 'data/synthetic/generator_config.json').read_text()) if self.source_type == 'synthetic' else {}
        dict_rows = pd.read_csv(ROOT / 'data/synthetic/feature_dictionary.csv').fillna('').to_dict('records')
        dates = [str(pd.Timestamp(d).date()) for d in self.dates]
        return clean({
            'name': self.name, 'label': self.protocol.get('dataset_label', self.name), 'source_type': self.source_type,
            'source': 'Synthetic demo dataset' if self.source_type == 'synthetic' else 'Club dataset', 'season_label': self.meta.get('season_label'),
            'url': None, 'doi': None, 'license': 'Synthetic (generated); see sources' if self.source_type == 'synthetic' else 'Club-owned data',
            'attribution': 'Fictional players simulated from SoccerMon (CC BY 4.0) and dcaribou/Transfermarkt (CC0) reference patterns.' if self.source_type == 'synthetic' else '',
            'sha256': hashlib.sha256((self.dir / 'player_day_features.parquet').read_bytes()).hexdigest(),
            'teams': self.team_ids, 'team_names': dict(zip(self.teams.team_id, self.teams.team_name)), 'roster': self.roster,
            'min_date': dates[0], 'max_date': dates[-1], 'default_as_of': self.protocol.get('default_as_of', dates[len(dates) // 2]),
            'warmup_until': str((self.first_date + pd.Timedelta(days=self.meta.get('warmup_days', 0))).date()),
            'counts': {'athletes': len(self.players), 'teams': len(self.teams), 'wellness_reports': int(reported.shape[0]), 'player_days': len(w),
                       'training_sessions': int(pd.read_parquet(self.dir / 'training_sessions.parquet', columns=['session_id']).shape[0]),
                       'fixtures': len(self.fixtures), 'injury_reports': len(self.injuries), 'injury_events': len(self.injuries), 'illness_events': len(self.illness)},
            'available_dates': {t: dates for t in self.team_ids},
            'audit': {'missing_fraction': {c: float(reported[c].isna().mean()) for c in ['readiness', 'fatigue', 'sleep_quality', 'sleep_duration_hours', 'soreness', 'stress', 'mood']},
                      'report_rate': float(w.wellness_report_present.mean()), 'cohorts': cohorts,
                      'duplicates': 'One wellness row per player-day; missing reports stay missing (never filled).',
                      'membership': 'Every listed player is monitored for the whole dataset window.'},
            'dictionary_rows': dict_rows, 'dictionary': '', 'protocol_json': self.protocol, 'protocol': '',
            'injury_model': {'enabled': self.models.injury is not None, 'reason': 'Experimental 7-day injury-onset model trained on this dataset.' + (' Injury outcomes are simulated from stated assumptions.' if self.source_type == 'synthetic' else '')},
            'quality': quality, 'sources': sources, 'assumptions': config.get('assumptions', []), 'data_contract': CONTRACT, 'timeline': self.meta.get('timeline'),
            'generation': {k: self.meta.get(k) for k in ['generation_version', 'scenario_id', 'seed', 'created_utc', 'winter_breaks']}})

    def squad(self, team, t):
        t = _ts(t); self.require_team(team); self.require_date(t)
        ids = [r['athlete_id'] for r in self.roster if r['team_id'] == team]
        f = self.rows_at(ids, t)
        statuses = [self.known_status(a, t) for a in ids]
        rpreds, ipreds = self._score(f, statuses)
        info = {r['athlete_id']: r for r in self.roster}
        order = {'ALERT': 0, 'WATCH': 1, 'INSUFFICIENT_DATA': 2, 'MODEL_UNAVAILABLE': 3, 'ROUTINE': 4}
        rows = []
        for k, (p, ip) in enumerate(zip(rpreds, ipreds)):
            row = f.iloc[k]
            p = self._snapshot(p, row)
            p.update(team_id=team, readiness_latest=clean(row.readiness_latest), readiness_baseline=clean(row.readiness_mean_28d), load_7d=clean(row.load_sum_7d),
                     player_name=info[ids[k]]['name'], position=info[ids[k]]['position'], shirt_number=info[ids[k]]['shirt_number'], availability=statuses[k],
                     minutes_last_28d=clean(row.minutes_last_28d), prior_injury_count=clean(row.prior_injury_count), injury=ip)
            rows.append(p)
        rows.sort(key=lambda p: (order[p['status']], -(p['probability'] if p['probability'] is not None else -1), p['athlete_id']))
        w = self.wellness
        hist = w[(w.team_id == team) & (w.date < t) & (w.date >= t - pd.Timedelta(days=28))]
        trend = hist.groupby('date').agg(readiness=('readiness', 'mean'), reports=('readiness', 'count')).reset_index()
        trend['report_date'] = trend.date.dt.strftime('%Y-%m-%d')
        inj_counts = {s: sum(r['injury']['status'] == s for r in rows) for s in ['ELEVATED', 'TYPICAL', 'NOT_SCORED', 'MODEL_UNAVAILABLE']}
        avail = {s: sum(r['availability'] == s for r in rows) for s in ['available', 'injured', 'ill', 'unknown']}
        return clean({'team_id': team, 'team_name': info[ids[0]]['team_name'] if ids else team, 'as_of': str(t.date()), 'mode': 'historical_replay',
                      'cohort': self.cohort(team, t), 'rows': rows, 'counts': {s: sum(r['status'] == s for r in rows) for s in order},
                      'injury_counts': inj_counts, 'availability_counts': avail, 'trend': trend[['report_date', 'readiness', 'reports']].to_dict('records'),
                      'model_version': self.models.readiness[1]['model_version'] if self.models.readiness else None, 'endpoint': 'readiness_decline_3d',
                      'injury_model_version': self.models.injury[1]['model_version'] if self.models.injury else None, 'source_type': self.source_type})

    def _player_history(self, aid, t, days=60):
        w = self.wellness_by_player[aid]
        h = w[(w.date < t) & (w.date >= t - pd.Timedelta(days=days))].copy()
        mins = self.appearances[(self.appearances.player_id == aid)].groupby('match_date').minutes_played.sum()
        h['match_minutes'] = h.date.map(mins).fillna(0)
        h['report_date'] = h.date.dt.strftime('%Y-%m-%d')
        return h

    def _risk_history(self, aid, t, days=28):
        dates = pd.date_range(t - pd.Timedelta(days=days), t, freq='D')
        dates = [d for d in dates if d >= self.first_date]
        f = self.panel_idx.reindex(pd.MultiIndex.from_arrays([[aid] * len(dates), dates])).reset_index()
        f.columns = ['player_id', 'date'] + list(f.columns[2:])
        preds = self.models.readiness_frame(f)
        inj = self.models.injury_frame(f, [self.known_status(aid, d) for d in dates])
        return [{'as_of': str(d.date()), 'probability': p['probability'], 'status': p['status'], 'injury_probability': i['probability']} for d, p, i in zip(dates, preds, inj)]

    def prediction(self, aid, t, explain=True, mode='historical_replay'):
        t = _ts(t); self.require_athlete(aid); self.require_date(t)
        f = self.rows_at([aid], t)
        st = self.known_status(aid, t)
        p, ip = self._score(f, [st], mode)
        p, ip = p[0], ip[0]
        row = f.iloc[0]
        if explain and p['probability'] is not None:
            try:
                p['explanation'] = self.models.readiness_explain(row)
            except Exception:  # noqa: BLE001
                p['reasons'].append('explanation_unavailable')
        if explain and ip['probability'] is not None:
            ip['explanation'] = self.models.injury_explain(row)
        p = self._snapshot(p, row)
        return p, ip, row, st

    def athlete(self, aid, t):
        t = _ts(t)
        p, ip, row, st = self.prediction(aid, t)
        info = next(r for r in self.roster if r['athlete_id'] == aid)
        h = self._player_history(aid, t)
        fields = ['report_date', 'readiness', 'fatigue', 'fatigue_burden', 'sleep_quality', 'sleep_duration_hours', 'soreness', 'stress', 'mood', 'load', 'session_count',
                  'match_minutes', 'availability_status']
        inj = self.injuries[(self.injuries.player_id == aid) & (self.injuries.injury_onset_date < t)].copy()
        ongoing = inj.return_date.isna() | (inj.return_date >= t)
        inj.loc[ongoing, ['days_missed', 'games_missed']] = np.nan
        inj['return_date'] = inj.return_date.where(~ongoing)
        injuries = [{'injury_event_id': r.injury_event_id, 'onset': str(r.injury_onset_date.date()), 'body_area': r.injury_body_area, 'severity': r.severity,
                     'days_missed': clean(r.days_missed), 'games_missed': clean(r.games_missed), 'return_date': None if pd.isna(r.return_date) else str(pd.Timestamp(r.return_date).date()),
                     'status': 'ongoing (return date not yet known)' if o else 'completed'} for r, o in zip(inj.itertuples(), ongoing)]
        ill = self.illness[(self.illness.player_id == aid) & (self.illness.illness_onset_date < t)]
        illnesses = [{'onset': str(r.illness_onset_date.date()), 'days_ill': None if r.illness_onset_date + pd.Timedelta(days=int(r.days_ill)) >= t else int(r.days_ill),
                      'symptoms': r.symptoms} for r in ill.itertuples()]
        a = self.appearances[(self.appearances.player_id == aid) & (self.appearances.match_date < t)].sort_values('match_date', ascending=False).head(12)
        apps = [{'date': str(r.match_date.date()), 'role': r.match_role, 'minutes': int(r.minutes_played), 'goals': int(r.goals), 'assists': int(r.assists)} for r in a.itertuples()]
        reports = h[h.injury_report_present.fillna(False)] if 'injury_report_present' in h else h.iloc[0:0]
        return clean({'athlete_id': aid, 'team_id': info['team_id'], 'as_of': str(t.date()), 'mode': 'historical_replay', 'profile': {**info, 'age': row.age},
                      'availability': st, 'history': h[fields].to_dict('records'),
                      'injury_reports': [{'report_date': r.report_date, 'report': f'{r.self_reported_injury_location} ({r.self_reported_injury_severity})'} for r in reports.itertuples()],
                      'injury_events': injuries, 'illness_events': illnesses, 'appearances': apps, 'prediction': p, 'injury_prediction': ip,
                      'risk_history': self._risk_history(aid, t), 'baseline': row.readiness_mean_28d,
                      'match_load': {k: clean(row.get(k)) for k in ['minutes_last_7d', 'minutes_last_28d', 'matches_last_14d', 'days_since_last_match', 'consecutive_starts']},
                      'secondary_endpoint': {'available': self.models.injury is not None, 'reason': 'Experimental 7-day injury-onset model; see the injury card.'}})

    # ------------------------------------------------------------------ sandbox / what-if
    def _features_from(self, tables, aid, t):
        r = player_features_as_of(tables, aid, t)
        r['eligible'] = bool((r.readiness_count_28d >= 14) & (r.readiness_count_7d >= 5) & (r.readiness_age <= 2) & (r.readiness_std_28d > 0))
        for p in POSITIONS:
            r[f'position_{p}'] = float(r.position == p)
        return r

    def _score_row(self, r, st, mode):
        f = pd.DataFrame([r])
        p = self.models.readiness_frame(f, mode)[0]; ip = self.models.injury_frame(f, [st])[0]
        if p['probability'] is not None:
            p['explanation'] = self.models.readiness_explain(r)
        if ip['probability'] is not None:
            ip['explanation'] = self.models.injury_explain(r)
        ranges = self.models.feature_ranges()
        p['out_of_distribution_features'] = [c for c, (lo, hi) in ranges.items() if pd.notna(r.get(c)) and ((pd.notna(lo) and r[c] < lo) or (pd.notna(hi) and r[c] > hi))]
        return p, ip

    def sandbox(self, payload, persist):
        aid = payload.athlete_id; self.require_athlete(aid)
        t = _ts(payload.context_as_of); self.require_date(t)
        st = self.known_status(aid, t)
        before, ibefore, row, _ = self.prediction(aid, t)
        w = self.wellness_by_player[aid].copy()
        values = {'readiness': payload.readiness, 'fatigue': payload.fatigue, 'fatigue_burden': 6 - payload.fatigue if payload.fatigue is not None else None,
                  'sleep_quality': payload.sleep_quality, 'sleep_duration_hours': payload.sleep_duration_hours}
        submitted = datetime.now(timezone.utc)
        tables = dict(self.tables)
        if persist:
            # Current check-in: shift a copy of the player's history so the context ends yesterday; score the next morning.
            today = pd.Timestamp(submitted.date()); shift = today - t
            w = w[w.date < t].copy(); w['date'] += shift
            new = {c: np.nan for c in w.columns}; new.update({k: v for k, v in values.items() if v is not None}, player_id=aid, team_id=w.team_id.iloc[0], date=today,
                                                                  wellness_report_present=True, availability_status='available', is_warmup=False, is_synthetic=self.source_type == 'synthetic')
            w = pd.concat([w, pd.DataFrame([new])], ignore_index=True)
            pl = self.players[self.players.player_id == aid].copy(); pl['date_of_birth'] = pl.date_of_birth + shift
            tables.update(players=pl, wellness_daily=w,
                          appearances=self.appearances[self.appearances.player_id == aid].assign(match_date=lambda x: x.match_date + shift),
                          fixtures=self.fixtures.assign(match_date=lambda x: x.match_date + shift),
                          injury_events=self.injuries[self.injuries.player_id == aid].assign(injury_onset_date=lambda x: x.injury_onset_date + shift, return_date=lambda x: x.return_date + shift))
            cutoff = today + pd.Timedelta(days=1)
        else:
            day = t - pd.Timedelta(days=1)
            m = w.date == day
            for k, v in values.items():
                if v is not None:
                    w.loc[m, k] = v
            w.loc[m, 'wellness_report_present'] = True
            tables['wellness_daily'] = w
            cutoff = t
        r = self._features_from(tables, aid, cutoff)
        after, iafter = self._score_row(r, st, 'sandbox')
        after.update(context_as_of=str(t.date()), submitted_at=submitted.isoformat(), sandbox_kind='current_checkin_with_shifted_context' if persist else 'historical_what_if')
        after['limitations'] = after['limitations'] + ['Copied historical context; model sensitivity only. Changes do not establish intervention effects or future outcomes.']
        if persist:
            after = self._snapshot(after, r)
            with self.db.connect() as db:
                db.execute('INSERT INTO sandbox_checkins VALUES (?,?,?,?)', (str(uuid.uuid4()), now(), payload.model_dump_json(), after['snapshot_id']))
        return clean({'before': before, 'after': after, 'injury_before': ibefore, 'injury_after': iafter, 'persisted': persist, 'context_as_of': str(t.date()),
                      'historical_records_changed': False,
                      'note': 'Current submission uses a shifted copy of history and next-morning cutoff.' if persist else 'What-if replaces the previous day in an ephemeral copy. Source records are untouched.'})

    def scenario(self, payload):
        """Training / match / sleep what-if on an in-memory copy of the player's past records."""
        aid = payload.athlete_id; self.require_athlete(aid)
        t = _ts(payload.as_of); self.require_date(t)
        st = self.known_status(aid, t)
        team = self.players.set_index('player_id').team_id[aid]
        w = self.wellness_by_player[aid].copy()
        base_tables = dict(self.tables, wellness_daily=w)
        before = self._features_from(base_tables, aid, t)
        e, changes = w.copy(), []
        if payload.sleep_hours_change:
            m = e.wellness_report_present & e.date.between(t - pd.Timedelta(days=payload.sleep_nights), t - pd.Timedelta(days=1))
            e.loc[m, 'sleep_duration_hours'] = (np.round((e.loc[m, 'sleep_duration_hours'] + payload.sleep_hours_change) * 2) / 2).clip(1, 12)
            changes.append(f'Sleep duration {payload.sleep_hours_change:+.1f} h on reported nights in the last {payload.sleep_nights} days')
        if payload.training_load_multiplier != 1:
            m = e.date.between(t - pd.Timedelta(days=7), t - pd.Timedelta(days=1))
            e.loc[m, 'load'] = e.loc[m, 'load'] * payload.training_load_multiplier
            changes.append(f'Logged training load x{payload.training_load_multiplier:.2f} over the last 7 days')
        if payload.rest_days:
            m = e.date.between(t - pd.Timedelta(days=payload.rest_days), t - pd.Timedelta(days=1))
            e.loc[m, ['load', 'session_count']] = np.nan
            changes.append(f'No sessions in the last {payload.rest_days} days (recorded as missing load, not zero)')
        apps, fx = self.appearances, self.fixtures
        if payload.extra_match_minutes:
            d = t - pd.Timedelta(days=payload.extra_match_days_ago)
            if ((fx.team_id == team) & (fx.match_date == d)).any():
                raise HTTPException(422, {'code': 'FIXTURE_ALREADY_ON_DATE'})
            fx = pd.concat([fx, pd.DataFrame([{'fixture_id': 'SCENARIO', 'team_id': team, 'match_date': d, 'competition_type': 'scenario'}])], ignore_index=True)
            apps = pd.concat([apps, pd.DataFrame([{'fixture_id': 'SCENARIO', 'team_id': team, 'player_id': aid, 'match_date': d,
                                                    'match_role': 'starter' if payload.extra_match_minutes >= 45 else 'sub_used', 'starter': payload.extra_match_minutes >= 45,
                                                    'minutes_played': payload.extra_match_minutes}])], ignore_index=True)
            m = e.date == d
            e.loc[m, 'load'] = e.loc[m, 'load'].fillna(0) + 7 * payload.extra_match_minutes
            e.loc[m, 'session_count'] = e.loc[m, 'session_count'].fillna(0) + 1
            changes.append(f'Extra match of {payload.extra_match_minutes} min {payload.extra_match_days_ago} day(s) ago (match RPE assumed 7)')
        if payload.drop_reports_days:
            m = e.date.between(t - pd.Timedelta(days=payload.drop_reports_days), t - pd.Timedelta(days=1))
            e.loc[m, WELL] = np.nan; e.loc[m, 'wellness_report_present'] = False
            changes.append(f'Wellness reports removed for the last {payload.drop_reports_days} days')
        after = self._features_from(dict(self.tables, wellness_daily=e, appearances=apps, fixtures=fx), aid, t)
        rb, ib = self._score_row(before, st, 'sandbox'); ra, ia = self._score_row(after, st, 'sandbox')
        feats = sorted(set(FEATURES) | set(self.models.injury[0]['features'] if self.models.injury else []))
        delta = []
        for c in feats:
            b, a = before.get(c), after.get(c)
            if not ((pd.isna(b) and pd.isna(a)) or (pd.notna(b) and pd.notna(a) and abs(float(a) - float(b)) < 1e-9)):
                delta.append({'feature': c, 'before': clean(b), 'after': clean(a)})
        return clean({'as_of': str(t.date()), 'athlete_id': aid, 'changes': changes or ['No inputs changed'], 'before': rb, 'after': ra, 'injury_before': ib, 'injury_after': ia,
                      'feature_changes': delta, 'persisted': False, 'historical_records_changed': False,
                      'evidence_category': 'hypothetical edit (assumption) -> recomputed features (derivation) -> model sensitivity (score)',
                      'note': 'Model sensitivity on an edited copy of past records. It does not show what would happen to an athlete and does not establish that any change prevents injury or improves readiness.'})

    # ------------------------------------------------------------------ review queue
    def _episode_start(self, aid, t, key):
        hist = self._risk_history(aid, t, days=60)
        start = t
        for h in reversed(hist[:-1]):
            hit = (h['status'] in ('ALERT', 'WATCH') and h['status'] == key) if key != 'INJURY' else (
                h['injury_probability'] is not None and self.models.injury and h['injury_probability'] >= self.models.injury[0]['threshold_elevated'])
            if not hit:
                break
            start = pd.Timestamp(h['as_of'])
        return start

    def alerts(self, team, t, status=None):
        t = _ts(t)
        if status and status not in ['ALERT', 'WATCH', 'INJURY', 'INSUFFICIENT_DATA', 'ROUTINE']:
            raise HTTPException(422, {'code': 'INVALID_STATUS'})
        rows = []
        mv = self.models.readiness[1]['model_version'] if self.models.readiness else None
        for p in self.squad(team, t)['rows']:
            kinds = []
            if p['status'] in ('ALERT', 'WATCH'):
                kinds.append(p['status'])
            if p['injury']['status'] == 'ELEVATED':
                kinds.append('INJURY')
            if not kinds or (status and status not in kinds):
                continue
            key = status or kinds[0]
            start = self._episode_start(p['athlete_id'], t, key)
            aid = hashlib.sha256(f"{p['athlete_id']}|{key}|{start.date()}|{mv}".encode()).hexdigest()[:24]
            with self.db.connect() as db:
                db.execute('INSERT OR IGNORE INTO alerts VALUES (?,?,?,?,?)', (aid, p['athlete_id'], str(t.date()), key, mv))
            rows.append(dict(p, alert_id=aid, queue_reasons=kinds, episode_start=str(start.date()), review=self.db.review(aid)))
        return clean({'rows': rows, 'mode': 'historical_replay', 'as_of': str(t.date()), 'team_id': team,
                      'note': 'Readiness Alert/Watch episodes and elevated injury-onset scores. Reviews never change model state.'})

    # ------------------------------------------------------------------ replay outcome
    def outcome(self, aid, t, snapshot_id):
        t = _ts(t); self.require_athlete(aid)
        with self.db.connect() as db:
            row = db.execute('SELECT * FROM predictions WHERE snapshot_id=?', (snapshot_id,)).fetchone()
        if not row or row['athlete_id'] != aid or row['as_of'][:10] != str(t.date()) or row['mode'] != 'historical_replay':
            raise HTTPException(422, {'code': 'SNAPSHOT_MISMATCH'})
        # Explicit reveal-only label path. Never fed back into scoring.
        cal = wellness_calendar(self.wellness_by_player[aid], self.ssm)
        f = self.panel_idx.loc[(aid, t)]
        frow = pd.DataFrame([{'athlete_id': aid, 'as_of': t, 'season': season_id(t, self.ssm),
                              'readiness_mean_28d': f.readiness_mean_28d, 'readiness_std_28d': f.readiness_std_28d, 'readiness_count_28d': f.readiness_count_28d}])
        label = build_labels(cal, frow).iloc[0].label
        c = cal.set_index('report_date')
        obs = [{'date': (t + pd.Timedelta(days=k)).date().isoformat(), 'readiness': clean(c.readiness.get(t + pd.Timedelta(days=k)))} for k in [1, 2, 3]]
        thr = clean(f.readiness_mean_28d - f.readiness_std_28d)
        onsets = self.injuries[(self.injuries.player_id == aid) & (self.injuries.injury_onset_date > t) & (self.injuries.injury_onset_date <= t + pd.Timedelta(days=7))]
        st = self.status_idx.get((aid, t), 'unknown')
        inj_outcome = None if st != 'available' or t + pd.Timedelta(days=7) > self.last_date else bool(len(onsets))
        return clean({'snapshot_id': snapshot_id, 'as_of': str(t.date()), 'outcome': None if pd.isna(label) else bool(label), 'observations': obs, 'anchor_threshold': thr,
                      'lead_time_days': next((k + 1 for k, x in enumerate(obs) if x['readiness'] is not None and thr is not None and x['readiness'] <= thr), None),
                      'injury_outcome': inj_outcome, 'injury_onsets': [{'date': str(r.injury_onset_date.date()), 'body_area': r.injury_body_area, 'severity': r.severity} for r in onsets.itertuples()],
                      'note': 'Observed follow-up; unknown is not a negative. Lead time is cutoff to first observed threshold crossing, not clinical onset.'})

    def metrics(self, cohort=None):
        if not self.metrics_report:
            return {'available': False, 'reason': 'Models for this dataset have not been trained/evaluated (python -m synth.train_bundle).', 'pending': ['held_out_evaluation']}
        r = json.loads(json.dumps(self.metrics_report))
        if cohort:
            if cohort not in r['cohorts']:
                raise HTTPException(404, {'code': 'COHORT_NOT_FOUND'})
            r['cohorts'] = {cohort: r['cohorts'][cohort]}
        return r

    # ------------------------------------------------------------------ search
    def search(self, q='', team=None, position=None, availability=None, t=None, limit=100):
        t = _ts(t) if t else pd.Timestamp(self.protocol.get('default_as_of'))
        rows = self.roster
        if q:
            ql = q.strip().lower()
            rows = [r for r in rows if ql in r['name'].lower() or ql in r['athlete_id'].lower() or ql == str(r['shirt_number'])]
        if team: rows = [r for r in rows if r['team_id'] == team]
        if position: rows = [r for r in rows if r['position'] == position]
        out = []
        for r in rows:
            st = self.known_status(r['athlete_id'], t)
            if availability and st != availability:
                continue
            out.append(dict(r, availability=st))
        return clean({'as_of': str(t.date()), 'total': len(out), 'rows': out[:limit]})
