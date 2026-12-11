"""Import only the official subjective archive; never extract untrusted paths."""
import argparse
import hashlib
import io
import json
import urllib.request
import zipfile
import pandas as pd
from ml.common import ROOT, digest, save_json

DATA = ROOT / 'data/processed'  # SoccerMon reference tables used to fit the synthetic generator (git-ignored)
from ml.preprocessing import aggregate_sessions, make_athlete_calendar

URL = 'https://zenodo.org/api/records/10033832/files/subjective.zip/content'
MD5 = 'a3e86aeca611f77c9331a535eae00bf7'
FIELDS = ['readiness','fatigue','sleep_quality','sleep_duration','soreness','stress','mood']

def load_raw(path):
    if hashlib.md5(path.read_bytes()).hexdigest() != MD5:
        raise ValueError('Archive checksum differs from frozen Zenodo record 10033832')
    with zipfile.ZipFile(path) as z:
        tables = []
        for field in FIELDS:
            wide = pd.read_csv(z.open(f'subjective/wellness/{field}.csv'))
            wide = wide.rename(columns={wide.columns[0]:'report_date'})
            wide['report_date'] = pd.to_datetime(wide.report_date, format='%d.%m.%Y', errors='raise')
            if wide.report_date.duplicated().any(): raise ValueError('Conflicting source dates')
            long = wide.melt(id_vars='report_date', var_name='athlete_id', value_name=field)
            tables.append(long.set_index(['athlete_id','report_date']))
        wellness = pd.concat(tables, axis=1).dropna(how='all').reset_index()
        for field in FIELDS:
            lo, hi = (1,10) if field=='readiness' else (0,24) if field=='sleep_duration' else (1,5)
            if not wellness[field].dropna().between(lo,hi).all(): raise ValueError(f'Invalid {field}')
        wellness['fatigue_burden'] = 6 - wellness.fatigue
        wellness['sleep_duration_hours'] = wellness.sleep_duration
        sessions = pd.DataFrame([dict(x,athlete_id=a,source_index=i) for a,rows in json.loads(z.read('subjective/training-load/session.json')).items() for i,x in enumerate(rows)])
        sessions['report_date'] = pd.to_datetime(sessions.pop('date'), format='%d.%m.%Y', errors='raise')
        if not sessions.rpe.dropna().between(0,10).all() or (sessions.duration.dropna()<0).any(): raise ValueError('Invalid session scale')
        injury = pd.read_csv(z.open('subjective/injury/injury.csv')).rename(columns={'player_name':'athlete_id','timestamp':'report_date','type':'report'})
        injury['report_date'] = pd.to_datetime(injury.report_date, format='%d.%m.%Y', errors='raise')
    return wellness, sessions, injury

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--download',action='store_true');args=parser.parse_args()
    path=ROOT/'data/raw/subjective.zip';path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists() and args.download: urllib.request.urlretrieve(URL,path)
    if not path.exists(): raise SystemExit('Place official subjective.zip in data/raw or pass --download')
    wellness,sessions,injury=load_raw(path);daily=aggregate_sessions(sessions)
    calendar=make_athlete_calendar(wellness,daily);DATA.mkdir(parents=True,exist_ok=True)
    for name,frame in [('wellness',wellness),('sessions',sessions),('injuries',injury),('calendar',calendar)]: frame.to_parquet(DATA/f'{name}.parquet',index=False)
    counts={'athletes':int(calendar.athlete_id.nunique()),'wellness_reports':len(wellness),'readiness_observations':int(wellness.readiness.count()),'training_sessions':len(sessions),'injury_reports':len(injury),'athlete_calendar_days':len(calendar)}
    audit={'counts':counts,'field_observations':wellness[FIELDS].count().to_dict(),'missing_fraction':wellness[FIELDS].isna().mean().to_dict(),'session_identical_value_rows':int(sessions.duplicated(['athlete_id','report_date','rpe','duration','srpe']).sum()),'injury_identical_rows':int(injury.duplicated().sum()),'srpe_mismatch':int((sessions.srpe != sessions.rpe*sessions.duration).sum()),'cohorts':calendar.groupby(['team_id','season']).agg(rows=('report_date','size'),athletes=('athlete_id','nunique'),readiness_observations=('readiness','count')).reset_index().to_dict('records'),'membership':'Inferred independently per athlete/year from first to last observed wellness/session. No cross-year history.','duplicates':'Retain session occurrences: no session ID/time exists to distinguish genuine equal sessions. Injury duplicates retained as reports, never events. Wellness unique athlete-day cells.','raw_ranges':{c:[wellness[c].min(),wellness[c].max()] for c in FIELDS}}
    manifest={'source':'SoccerMon','record':'10033832','url':'https://zenodo.org/records/10033832','doi':'10.5281/zenodo.10033832','license':'CC BY 4.0','attribution':'Midoglu et al. (2024), SoccerMon, Scientific Data. https://doi.org/10.1038/s41597-024-03386-x','archive_bytes':path.stat().st_size,'md5':MD5,'sha256':digest(path),'counts':counts,'teams':sorted(calendar.team_id.unique()),'min_date':str(calendar.report_date.min().date()),'max_date':str(calendar.report_date.max().date()),'processed_hash':digest(DATA/'calendar.parquet'),'available_dates':{t:sorted(g.report_date.dt.strftime('%Y-%m-%d').unique()) for t,g in calendar.groupby('team_id')},'audit':audit}
    save_json(DATA/'data_manifest.json',manifest);save_json(DATA/'data_audit.json',audit)
    print(json.dumps(counts,indent=2))

if __name__=='__main__': main()
