"""Managed preview adapter; local users should use scripts/start.py."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import uvicorn
p=argparse.ArgumentParser();p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8001);p.add_argument('--strictPort',action='store_true');a=p.parse_args()
uvicorn.run('backend.main:app',host=a.host,port=a.port)
