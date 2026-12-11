"""Tests for the dataset-driven prototype: generator, features, ingest (bring-your-own-data), locked models and API."""
import hashlib
import json
import os

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from ml.common import ROOT
from ml.feature_engineering import FEATURES as READINESS_FEATURES
from ml.predict import Predictor
from synth import generate, quality
from synth.common import SYNTHETIC
from synth.features import player_features_as_of, build, MATCH_FEATURES, INJURY_FEATURES, season_id
from synth.ingest import ingest, export_contract, ContractError
from synth.scoring import Models

RUN = 'pytest_debug'
DEMO = SYNTHETIC / 'season_2025_26'
TABLES = ['players', 'fixtures', 'appearances', 'wellness_daily', 'injury_events']
COLS = READINESS_FEATURES + MATCH_FEATURES + INJURY_FEATURES + ['age', 'wellness_missing_rate_7d']


def tables_of(d):
    t = {n: pd.read_parquet(d / f'{n}.parquet') for n in TABLES}
    t['season_start_month'] = json.loads((d / 'dataset_protocol.json').read_text())['season_start_month']
    return t


@pytest.fixture(scope='module')
def run_tables():
    generate.run('debug', 'default', 7, RUN)
    build(RUN)
    d = SYNTHETIC / RUN
    yield {n: pd.read_parquet(d / f'{n}.parquet') for n in TABLES + ['training_sessions', 'teams', 'illness_events', 'player_day_features', 'labels']}


def test_generation_is_deterministic():
    config, params = generate.load_inputs()
    frames = []
    for _ in range(2):
        g = generate.Generator(generate.apply_scenario(config, 'default'), params, 'debug', 99)
        g.build_population(); g.build_fixtures(); g.simulate()
        frames.append(g.wellness)
    pd.testing.assert_frame_equal(frames[0], frames[1])


def test_timeline_is_the_2025_26_season():
    meta = json.loads((DEMO / 'run_manifest.json').read_text())
    assert meta['timeline'] == ['2025-07-01', '2026-06-30']
    w = pd.read_parquet(DEMO / 'wellness_daily.parquet', columns=['player_id', 'date'])
    assert w.player_id.nunique() == 500 and w.date.nunique() == 365
    fx = pd.read_parquet(DEMO / 'fixtures.parquet')
    assert fx.match_date.min() >= pd.Timestamp('2025-08-01') and fx.match_date.max() <= pd.Timestamp('2026-05-31')
    assert pd.read_parquet(DEMO / 'teams.parquet').shape[0] == 21


def test_season_id_respects_start_month():
    assert season_id(pd.Timestamp('2025-07-01'), 7) == 2025 and season_id(pd.Timestamp('2026-06-30'), 7) == 2025
    assert season_id(pd.Timestamp('2026-07-01'), 7) == 2026 and season_id(pd.Timestamp('2021-03-01'), 1) == 2021


def test_integrity_checks_pass(run_tables):
    t = {k: run_tables[k] for k in ['players', 'teams', 'fixtures', 'appearances', 'training_sessions', 'wellness_daily', 'injury_events', 'illness_events']}
    config = json.loads((SYNTHETIC / 'generator_config.json').read_text())
    checks = quality.integrity(RUN, t, run_tables['player_day_features'], run_tables['labels'], config, 7)
    failed = {k: v for k, v in checks.items() if not v['pass']}
    assert not failed, failed


def test_every_table_is_synthetic_and_ids_fictional(run_tables):
    for name in ['players', 'appearances', 'wellness_daily', 'player_day_features', 'labels']:
        assert run_tables[name].is_synthetic.all()
    assert run_tables['players'].player_id.str.fullmatch(r'AG-SYN-\d{6}').all()
    assert run_tables['players'].team_id.str.fullmatch(r'AG-SYN-T\d{2}').all()


def test_future_perturbation_does_not_change_features(run_tables):
    t0 = {k: run_tables[k] for k in TABLES}; t0['season_start_month'] = 7
    pid = t0['players'].player_id.iloc[3]
    t = t0['wellness_daily'].date.min() + pd.Timedelta(days=45)
    before = player_features_as_of(t0, pid, t)
    m = {k: (v.copy() if isinstance(v, pd.DataFrame) else v) for k, v in t0.items()}
    w = m['wellness_daily']; fut = (w.player_id == pid) & (w.date >= t)
    w.loc[fut, ['readiness', 'sleep_duration_hours', 'fatigue_burden', 'sleep_quality']] = [1.0, 3.0, 5.0, 1.0]
    w.loc[fut, 'load'] = 5000.0
    a = m['appearances']; a.loc[(a.player_id == pid) & (a.match_date >= t), 'minutes_played'] = 120
    extra = pd.DataFrame([{'injury_event_id': 'X', 'player_id': pid, 'team_id': t0['players'].team_id.iloc[3], 'injury_onset_date': t,
                           'injury_body_area': 'knee', 'severity': 'major', 'days_missed': 30, 'return_date': t + pd.Timedelta(days=30), 'games_missed': 3}])
    m['injury_events'] = pd.concat([m['injury_events'], extra], ignore_index=True)
    after = player_features_as_of(m, pid, t)
    assert np.array_equal(np.nan_to_num(after[COLS].astype(float).to_numpy(), nan=-1), np.nan_to_num(before[COLS].astype(float).to_numpy(), nan=-1))


def test_online_features_equal_batch_panel_on_demo():
    t = tables_of(DEMO); panel = pd.read_parquet(DEMO / 'player_day_features.parquet')
    for r in panel.sample(15, random_state=11).itertuples():
        s = player_features_as_of(t, r.player_id, r.date)
        a = s[COLS].astype(float).to_numpy(); b = panel.loc[r.Index, COLS].astype(float).to_numpy()
        assert np.array_equal(np.nan_to_num(a, nan=-999), np.nan_to_num(b, nan=-999)), (r.player_id, r.date)


def test_labels_are_separate_and_injury_label_excludes_unavailable(run_tables):
    panel, labels = run_tables['player_day_features'], run_tables['labels']
    assert not {'readiness_decline_3d', 'new_injury_onset_7d', 'label'} & set(panel.columns)
    j = labels.merge(run_tables['wellness_daily'][['player_id', 'date', 'availability_status']], on=['player_id', 'date'])
    assert j.loc[j.availability_status != 'available', 'new_injury_onset_7d'].isna().all()


def test_ingest_round_trip_reproduces_features(run_tables, tmp_path):
    """Bring-your-own-data path: export a dataset to the CSV contract, ingest it, rebuild features -> identical model inputs."""
    src = export_contract(RUN, tmp_path / 'club_csvs')
    out = tmp_path / 'club_dataset'
    counts = ingest(src, out)
    assert counts['players'] == 50
    build(str(out))
    a = pd.read_parquet(out / 'player_day_features.parquet').set_index(['player_id', 'date']).sort_index()
    b = run_tables['player_day_features'].set_index(['player_id', 'date']).sort_index()
    assert not a.is_synthetic.any()
    assert np.array_equal(np.nan_to_num(a[READINESS_FEATURES].astype(float).to_numpy(), nan=-9), np.nan_to_num(b[READINESS_FEATURES].astype(float).to_numpy(), nan=-9))
    for c in MATCH_FEATURES:
        assert np.allclose(a[c].fillna(-9), b[c].fillna(-9)), c


def test_ingest_rejects_bad_files(tmp_path):
    src = export_contract(RUN, tmp_path / 'bad')
    w = pd.read_csv(src / 'wellness.csv'); w.loc[0, 'readiness'] = 14; w.loc[1, 'date'] = '31/07/2025'; w.to_csv(src / 'wellness.csv', index=False)
    with pytest.raises(ContractError) as e:
        ingest(src, tmp_path / 'never')
    assert 'readiness outside 1-10' in str(e.value) and 'invalid date' in str(e.value)


def test_locked_models_match_predictor_and_dataset_hashes():
    m = Models(DEMO)
    assert not m.errors and m.readiness and m.injury
    panel = pd.read_parquet(DEMO / 'player_day_features.parquet').sample(400, random_state=3).reset_index(drop=True)
    mine = m.readiness_frame(panel)
    ref = Predictor(*m.readiness)
    theirs = ref.predict_many(panel.rename(columns={'player_id': 'athlete_id', 'date': 'as_of'}))
    for a, b in zip(mine, theirs):
        assert a['status'] == b['status'] and a['reasons'] == b['reasons'] and a['conformal_set'] == b['conformal_set']
        assert (a['probability'] is None) == (b['probability'] is None)
        if a['probability'] is not None:
            assert abs(a['probability'] - b['probability']) < 1e-12


def test_injury_explanation_is_exact():
    m = Models(DEMO); b, _ = m.injury
    row = pd.read_parquet(DEMO / 'player_day_features.parquet').iloc[5000].copy()
    for p in ['Goalkeeper', 'Defender', 'Midfield', 'Attack']:
        row[f'position_{p}'] = float(row.position == p)
    e = m.injury_explain(row)
    assert abs(e['base_value'] + sum(f['contribution'] for f in e['features']) - e['model_output']) < 1e-9
    x = pd.DataFrame([row[b['features']].astype(float)])
    assert abs(1 / (1 + np.exp(-e['model_output'])) - b['base'].predict_proba(x)[0, 1]) < 1e-9


def test_metrics_report_is_locked_before_evaluation():
    r = json.loads((DEMO / 'metrics.json').read_text())
    assert r['model_manifest']['locked_before_test_evaluation'] and r['source_type'] == 'synthetic'
    assert len(r['cohorts']) == 2 and 'injury' in r and r['injury']['assumption_sensitivity']
    null = r['injury']['assumption_sensitivity']['season_2025_26_null_injury']
    assert all(v['auroc'] < 0.6 for v in null.values())


@pytest.fixture(scope='module')
def api(tmp_path_factory):
    os.environ['ATHLETEGUARD_DB'] = str(tmp_path_factory.mktemp('ds') / 'test.sqlite')
    os.environ.pop('ATHLETEGUARD_DATASET', None)
    from backend.main import app
    with TestClient(app) as c:
        yield c
    os.environ.pop('ATHLETEGUARD_DB', None)


def test_api_serves_dataset_contract(api):
    h = api.get('/api/v1/health').json()
    assert h['dataset'] == 'season_2025_26' and h['source_type'] == 'synthetic' and h['model_ready'] and h['injury_model_ready']
    d = api.get('/api/v1/dataset').json()
    assert len(d['teams']) == 21 and len(d['roster']) == 500 and d['min_date'] == '2025-07-01' and d['max_date'] == '2026-06-30'
    sq = api.get(f"/api/v1/squad?team_id={d['teams'][0]}&as_of={d['default_as_of']}").json()
    assert sq['rows'] and all(r['team_id'] == d['teams'][0] for r in sq['rows'])
    r = sq['rows'][0]
    for k in ['athlete_id', 'status', 'probability', 'conformal_set', 'quality', 'snapshot_id', 'player_name', 'injury', 'availability']:
        assert k in r
    assert not any(k in sq for k in ['label', 'outcome', 'future_observed_days'])


def test_api_profile_is_past_only(api):
    d = api.get('/api/v1/dataset').json(); t = d['default_as_of']
    aid = api.get(f"/api/v1/squad?team_id={d['teams'][2]}&as_of={t}").json()['rows'][3]['athlete_id']
    p = api.get(f'/api/v1/athletes/{aid}?as_of={t}').json()
    assert all(h['report_date'] < t for h in p['history'])
    assert all(e['onset'] < t for e in p['injury_events'])
    for e in p['injury_events']:
        if e['status'].startswith('ongoing'):
            assert e['return_date'] is None and e['days_missed'] is None
    assert api.get(f'/api/v1/athletes/NOPE?as_of={t}').status_code == 404
    assert api.get(f"/api/v1/squad?team_id={d['teams'][0]}&as_of=2010-01-01").status_code == 422


def test_api_what_if_and_checkin_never_change_history(api):
    d = api.get('/api/v1/dataset').json(); t = d['default_as_of']
    aid = api.get(f"/api/v1/squad?team_id={d['teams'][1]}&as_of={t}").json()['rows'][0]['athlete_id']
    path = DEMO / 'wellness_daily.parquet'; h0 = hashlib.sha256(path.read_bytes()).hexdigest()
    sim = api.post('/api/v1/simulate', json={'mode': 'sandbox', 'athlete_id': aid, 'context_as_of': t, 'readiness': 2})
    assert sim.status_code == 200 and sim.json()['historical_records_changed'] is False
    sc = api.post('/api/v1/scenario', json={'athlete_id': aid, 'as_of': t, 'drop_reports_days': 7}).json()
    assert sc['after']['probability'] is None and sc['persisted'] is False
    sc2 = api.post('/api/v1/scenario', json={'athlete_id': aid, 'as_of': t, 'sleep_hours_change': -2, 'sleep_nights': 4}).json()
    assert any(f['feature'].startswith('sleep_duration_hours') for f in sc2['feature_changes'])
    assert api.post('/api/v1/scenario', json={'athlete_id': aid, 'as_of': t, 'sleep_hours_change': 10}).status_code == 422
    assert hashlib.sha256(path.read_bytes()).hexdigest() == h0


def test_api_review_queue_and_explicit_reveal(api):
    d = api.get('/api/v1/dataset').json(); t = d['default_as_of']; team = d['teams'][4]
    rows = api.get(f'/api/v1/alerts?team_id={team}&as_of={t}').json()['rows']
    assert rows and all(r['queue_reasons'] for r in rows)
    a = rows[0]
    assert api.patch(f"/api/v1/alerts/{a['alert_id']}", json={'acknowledged': True, 'note': 'pytest'}).status_code == 200
    assert api.get(f'/api/v1/alerts?team_id={team}&as_of={t}').json()['rows'][0]['review']['note'] == 'pytest'
    o = api.get(f"/api/v1/replay/outcome?athlete_id={a['athlete_id']}&as_of={t}&snapshot_id={a['snapshot_id']}").json()
    assert 'outcome' in o and 'injury_outcome' in o
    assert api.get(f"/api/v1/replay/outcome?athlete_id={a['athlete_id']}&as_of={t}&snapshot_id=bogus").status_code == 422
