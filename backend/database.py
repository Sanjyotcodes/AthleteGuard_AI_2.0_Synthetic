import json
import sqlite3
from datetime import datetime,timezone
from ml.common import clean

SCHEMA='''
CREATE TABLE IF NOT EXISTS athletes (athlete_id TEXT PRIMARY KEY, team_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wellness_reports (athlete_id TEXT, report_date TEXT, payload TEXT, PRIMARY KEY(athlete_id,report_date));
CREATE TABLE IF NOT EXISTS training_sessions (id INTEGER PRIMARY KEY, athlete_id TEXT, report_date TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS injury_reports (id INTEGER PRIMARY KEY, athlete_id TEXT, report_date TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS sandbox_checkins (id TEXT PRIMARY KEY, created_at TEXT, payload TEXT, snapshot_id TEXT);
CREATE TABLE IF NOT EXISTS predictions (snapshot_id TEXT PRIMARY KEY, mode TEXT, athlete_id TEXT, as_of TEXT, model_version TEXT, input_hash TEXT, created_at TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS alerts (id TEXT PRIMARY KEY, athlete_id TEXT, as_of TEXT, status TEXT, model_version TEXT);
CREATE TABLE IF NOT EXISTS alert_reviews (alert_id TEXT PRIMARY KEY REFERENCES alerts(id), acknowledged INTEGER, note TEXT, updated_at TEXT);
'''

def now():return datetime.now(timezone.utc).isoformat()

class Database:
    def __init__(self,path):
        self.path=path;path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:db.executescript(SCHEMA)
    def connect(self):
        db=sqlite3.connect(self.path,timeout=30);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON');return db
    def import_data(self,calendar,wellness,sessions,injuries,data_hash):
        with self.connect() as db:
            old=db.execute("SELECT value FROM metadata WHERE key='data_hash'").fetchone()
            if old:
                if old['value']!=data_hash:raise ValueError('Database belongs to different data version; use a new ATHLETEGUARD_DB path')
                return
            db.executemany('INSERT INTO athletes VALUES (?,?)',calendar[['athlete_id','team_id']].drop_duplicates().itertuples(index=False,name=None))
            for name,frame in [('wellness_reports',wellness),('training_sessions',sessions),('injury_reports',injuries)]:
                rows=[(r['athlete_id'],str(r['report_date'].date()),json.dumps(clean(r))) for r in frame.to_dict('records')]
                db.executemany(f'INSERT INTO {name} (athlete_id,report_date,payload) VALUES (?,?,?)',rows)
            db.execute('INSERT INTO metadata VALUES (?,?)',('data_hash',data_hash))
    def snapshot(self,prediction,input_hash):
        import hashlib
        identity='|'.join([prediction['mode'],prediction['athlete_id'],prediction['as_of'],str(prediction['model_version']),input_hash])
        sid=hashlib.sha256(identity.encode()).hexdigest()[:28]
        prediction=dict(prediction,snapshot_id=sid)
        with self.connect() as db:
            db.execute('INSERT OR IGNORE INTO predictions VALUES (?,?,?,?,?,?,?,?)',(sid,prediction['mode'],prediction['athlete_id'],prediction['as_of'],prediction['model_version'],input_hash,now(),json.dumps(clean(prediction))))
        return prediction
    def review(self,alert_id):
        with self.connect() as db:
            row=db.execute('SELECT acknowledged,note,updated_at FROM alert_reviews WHERE alert_id=?',(alert_id,)).fetchone()
            return dict(row) if row else None
