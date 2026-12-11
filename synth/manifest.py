"""Write data/synthetic/source_manifest.json from the Phase 1 profiles (no hand-copied numbers).
Run after synth.profile_soccermon and synth.profile_caribou: python -m synth.manifest
"""
import hashlib
import json
from datetime import date

from ml.common import save_json, digest
from synth.common import REPORTS, SYNTHETIC, RAW_ZIP, FIT_TEAM, FIT_SEASON, assert_not_source_data


def main():
    sm = json.loads((REPORTS / 'reference/soccermon_profile.json').read_text())
    ca = json.loads((REPORTS / 'reference/caribou_profile.json').read_text())
    manifest = {
        'generated': date.today().isoformat(),
        'sources': [
            {'id': 'SM', 'name': 'SoccerMon subjective archive', 'status': 'used',
             'url': 'https://zenodo.org/records/10033832', 'doi': '10.5281/zenodo.10033832', 'license': 'CC BY 4.0',
             'citation': 'Midoglu et al. (2024), Scientific Data 11, 553. https://doi.org/10.1038/s41597-024-03386-x',
             'local_path': 'data/raw/subjective.zip', 'md5': hashlib.md5(RAW_ZIP.read_bytes()).hexdigest(), 'sha256': digest(RAW_ZIP),
             'fit_partition': f'{FIT_TEAM} {FIT_SEASON}', 'fit_counts': sm['coverage'] | {'injury_report_rows': sm['injury_reports']['report_rows'],
                                                                                     'illness_reports': sm['illness']['reports'], 'game_performance_reports': sm['game_performance']['reports']},
             'excluded_from_fitting': ['TeamA 2021', 'TeamB 2020', 'TeamB 2021'],
             'transformations': 'normalised by ml.data_loader; profile statistics in reports/reference/soccermon_profile.json'},
            {'id': 'CA', 'name': 'dcaribou/transfermarkt-datasets', 'status': 'used (aggregate exposure templates only)',
             'url': 'https://github.com/dcaribou/transfermarkt-datasets', 'download_base': ca['source']['download_base'],
             'license': ca['source']['license'], 'snapshot_last_modified': ca['source']['snapshot_last_modified'],
             'files_sha256': ca['source']['sha256'], 'local_path': 'data/reference/caribou/snapshot_2026-09-05 (git-ignored)',
             'filters': {'league': ca['source']['league'], 'fit_seasons': ca['source']['fit_seasons'], 'holdout_seasons': ca['source']['holdout_seasons'],
                         'clubs': 'DK1 clubs of each season, all their tracked competitions'},
             'fit_counts': {'club_seasons': ca['fit']['calendar']['club_seasons'], 'player_club_seasons': ca['fit']['player_seasons']['player_club_seasons'],
                            'lineup_rows': ca['fit']['exposure']['lineup_rows'], 'players': ca['fit']['profiles']['players']},
             'integrity_notes': {'lineup_duplicate_game_player_rows': ca['source']['lineup_duplicate_game_player_rows'],
                                 'fit_starters_without_minutes': ca['fit']['exposure']['starters_missing_minutes']},
             'domain_shift': "Men's professional football (Denmark); cohort is fictional elite women. Exposure patterns are ASSUMPTION-tagged templates.",
             'rights_note': ca['source']['rights_note']},
            {'id': 'TI', 'name': 'salimt/football-datasets injury histories', 'status': 'BLOCKED',
             'url': 'https://github.com/salimt/football-datasets', 'license': None,
             'reason': 'Repository reports no licence (GitHub API license=null, checked 2026-12-06). Not downloaded. Injury hazard and durations are explicit assumptions.'},
        ],
        'not_used': ['SoccerMon objective/GPS archives', 'Live Transfermarkt website', 'Any real player identity, name or image'],
    }
    out = assert_not_source_data(SYNTHETIC / 'source_manifest.json')
    save_json(out, manifest)
    print(out.name, [s['id'] + ':' + s['status'] for s in manifest['sources']])


if __name__ == '__main__':
    main()
