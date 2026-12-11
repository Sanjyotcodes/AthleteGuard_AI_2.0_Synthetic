import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from fastapi import FastAPI,HTTPException,Query,Request
from fastapi.responses import JSONResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from backend.database import now
from backend.schemas import SandboxInput,ReviewInput,Prediction,ScenarioInput
from backend.dataset_service import DatasetService
from ml.common import ROOT,clean

def dataset_location():
    # Which dataset this server shows. Default: the synthetic 2025/26 season. Club data converted with
    # synth.ingest is served by pointing ATHLETEGUARD_DATASET at its folder.
    name=os.environ.get('ATHLETEGUARD_DATASET','season_2025_26')
    p=Path(name)
    return p if p.is_absolute() or p.exists() else ROOT/'data/synthetic'/name

@asynccontextmanager
async def lifespan(app):
    d=dataset_location()
    app.state.service=DatasetService(d,Path(os.environ.get('ATHLETEGUARD_DB',str(ROOT/f'data/athleteguard_{d.name}.sqlite'))))
    yield

app=FastAPI(title='AthleteGuard AI',version='2.0.0',lifespan=lifespan)

@app.exception_handler(HTTPException)
async def domain_error(request,exc):
    return JSONResponse(status_code=exc.status_code,content={'error':exc.detail})

def state(request)->DatasetService:return request.app.state.service
def require_model(p):
    if p['status']=='MODEL_UNAVAILABLE':raise HTTPException(503,{'code':'MODEL_UNAVAILABLE','reasons':p['reasons'],'recovery':'Run python -m synth.train_bundle for this dataset, then restart.'})

@app.get('/api/v1/health')
def health(request:Request):return state(request).health()

@app.get('/api/v1/dataset')
def dataset(request:Request):return state(request).dataset()

@app.get('/api/v1/squad')
def squad(request:Request,as_of:date,team_id:str):return state(request).squad(team_id,as_of)

@app.get('/api/v1/athletes/{athlete_id}')
def athlete(request:Request,athlete_id:str,as_of:date):return state(request).athlete(athlete_id,as_of)

@app.get('/api/v1/athletes/{athlete_id}/prediction',response_model=Prediction)
def prediction(request:Request,athlete_id:str,as_of:date):
    p=state(request).prediction(athlete_id,as_of)[0];require_model(p);return clean(p)

def sandbox(s,payload,persist):
    r=s.sandbox(payload,persist);require_model(r['after']);return r

@app.post('/api/v1/simulate')
def simulate(request:Request,payload:SandboxInput):return sandbox(state(request),payload,False)

@app.post('/api/v1/check-ins')
def checkin(request:Request,payload:SandboxInput):return sandbox(state(request),payload,True)

@app.get('/api/v1/alerts')
def alerts(request:Request,as_of:date,team_id:str,status:str|None=None):return state(request).alerts(team_id,as_of,status)

@app.patch('/api/v1/alerts/{alert_id}')
def review(request:Request,alert_id:str,payload:ReviewInput):
    s=state(request)
    with s.db.connect() as db:
        if not db.execute('SELECT id FROM alerts WHERE id=?',(alert_id,)).fetchone():raise HTTPException(404,{'code':'ALERT_NOT_FOUND'})
        db.execute('INSERT INTO alert_reviews VALUES (?,?,?,?) ON CONFLICT(alert_id) DO UPDATE SET acknowledged=excluded.acknowledged,note=excluded.note,updated_at=excluded.updated_at',(alert_id,int(payload.acknowledged),payload.note,now()))
    return s.db.review(alert_id)

@app.get('/api/v1/replay')
def replay(request:Request,as_of:date,team_id:str):return state(request).squad(team_id,as_of)

@app.get('/api/v1/replay/outcome')
def outcome(request:Request,athlete_id:str,as_of:date,snapshot_id:str):return state(request).outcome(athlete_id,as_of,snapshot_id)

@app.get('/api/v1/metrics')
def metrics(request:Request,cohort:str|None=None):return state(request).metrics(cohort)

@app.get('/api/v1/players')
def players(request:Request,q:str='',team_id:str|None=None,position:str|None=None,availability:str|None=None,as_of:date|None=None,limit:int=Query(100,ge=1,le=500)):
    return state(request).search(q,team_id,position,availability,as_of,limit)

@app.post('/api/v1/scenario')
def scenario(request:Request,payload:ScenarioInput):return state(request).scenario(payload)

DIST=ROOT/'frontend/dist'
if (DIST/'assets').exists():app.mount('/assets',StaticFiles(directory=DIST/'assets'),name='assets')

@app.get('/{path:path}',include_in_schema=False)
def frontend(path:str):
    if path.startswith('api/'):raise HTTPException(404,{'code':'ENDPOINT_NOT_FOUND'})
    if (DIST/'index.html').exists():return FileResponse(DIST/'index.html')
    return JSONResponse(status_code=503,content={'error':'Frontend not built. Run npm ci and npm run build in frontend.'})
