"""Serve the bundled production frontend and API on loopback only."""
import argparse
import os
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT);sys.path.insert(0,str(ROOT))
p=argparse.ArgumentParser(description='Run AthleteGuard locally; no runtime downloads or training.')
p.add_argument('--port',type=int,default=8001)
a=p.parse_args()
if not 1<=a.port<=65535:raise SystemExit('Port must be 1–65535')
if not (ROOT/'frontend/dist/index.html').exists():raise SystemExit('Frontend missing. In frontend, run npm ci then npm run build.')
import uvicorn
print(f'AthleteGuard AI: http://127.0.0.1:{a.port} (Ctrl+C to stop)',flush=True)
uvicorn.run('backend.main:app',host='127.0.0.1',port=a.port)
