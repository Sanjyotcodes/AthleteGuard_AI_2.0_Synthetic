"""Phase 1 contract tests for the 2.0 synthetic pipeline (no synthetic data required)."""
import json

import pytest

from ml.common import ROOT
from ml.feature_engineering import FEATURES
from synth import dictionary
from synth.common import assert_not_source_data, SYNTHETIC

CONFIG = json.loads((SYNTHETIC / 'generator_config.json').read_text())


def by_field():
    return {e['field']: e for e in dictionary.E}


def test_dictionary_fields_unique_and_complete():
    fields = [e['field'] for e in dictionary.E]
    assert len(fields) == len(set(fields))
    for e in dictionary.E:
        assert set(e) == set(dictionary.COLUMNS)
        assert e['provenance'] in {'SM', 'CA', 'TI', 'DERIVED', 'ASSUMPTION', 'IDENTITY'}
        assert e['model_role'] in {'feature', 'label', 'key', 'display', 'metadata', 'generator_internal'}


def test_readiness_features_are_derived_features():
    d = by_field()
    for f in FEATURES:
        assert d[f]['model_role'] == 'feature' and d[f]['provenance'] == 'DERIVED'


def test_forbidden_inputs_are_never_features():
    d = by_field()
    for f in CONFIG['forbidden_model_inputs']:
        if f in d:
            assert d[f]['model_role'] != 'feature', f
    for f in ['player_id', 'player_name', 'team_id', 'readiness_decline_3d', 'new_injury_onset_7d', 'return_date', 'days_missed']:
        assert d[f]['model_role'] != 'feature'


def test_blocked_source_not_used_as_provenance():
    assert not [e['field'] for e in dictionary.E if e['provenance'] == 'TI']


@pytest.mark.parametrize('path', ['data/processed/calendar.parquet', 'data/raw', 'data/raw/subjective.zip'])
def test_source_data_paths_refused(path):
    with pytest.raises(PermissionError):
        assert_not_source_data(ROOT / path)


def test_synthetic_paths_allowed():
    assert assert_not_source_data(ROOT / 'data/synthetic/players.parquet')
    assert assert_not_source_data(ROOT / 'reports/reference/x.json')
