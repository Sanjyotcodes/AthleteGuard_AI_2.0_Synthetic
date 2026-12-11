"""Shared paths and constants for the synthetic pipeline."""
from pathlib import Path

from ml.common import ROOT

RAW_ZIP = ROOT / 'data/raw/subjective.zip'
SOCCERMON_PROCESSED = ROOT / 'data/processed'  # built by python -m ml.data_loader; read-only reference
REFERENCE = ROOT / 'data/reference'
SYNTHETIC = ROOT / 'data/synthetic'
REPORTS = ROOT / 'reports'

# Generator parameters are fitted on this SoccerMon partition only.
FIT_TEAM = 'TeamA'
FIT_SEASON = 2020

WELLNESS_FIELDS = ['readiness', 'fatigue', 'sleep_quality', 'sleep_duration_hours', 'soreness', 'stress', 'mood']
SCALES = {'readiness': (1, 10), 'fatigue': (1, 5), 'sleep_quality': (1, 5), 'sleep_duration_hours': (0, 24),
          'soreness': (1, 5), 'stress': (1, 5), 'mood': (1, 5)}

SOURCE_DATA_DIRS = [ROOT / p for p in ['data/raw', 'data/processed']]


def assert_not_source_data(path):
    """Refuse any pipeline write that would land inside the read-only source-data directories."""
    p = Path(path).resolve()
    for protected in SOURCE_DATA_DIRS:
        if p == protected.resolve() or protected.resolve() in p.parents:
            raise PermissionError(f'pipeline must not write to source data: {p}')
    return p
