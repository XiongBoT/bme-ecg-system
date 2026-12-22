"""Loopback-only presentation server. No access to cloud accounts or device databases."""
import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.gzip import GZipMiddleware
from .public_ecg import PUBLIC, replay_options
from .analysis import CASES, benchmarks, inputs, process, report, source_path, traces

ASSETS = Path(__file__).parent / "web"


def create_app(folder=None):
    store = Path(folder or os.getenv('LOCALAPPDATA') or Path.home()) / 'ECG-Course-1226'
    store.mkdir(parents=True, exist_ok=True)
    db = store / 'history.sqlite3'
    with closing(sqlite3.connect(db)) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS sessions(
          id TEXT PRIMARY KEY, stamp TEXT, kind TEXT, ticks INTEGER,
          planned INTEGER, fingerprint TEXT, rate REAL, quality REAL)""")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1','localhost'])
    app.add_middleware(GZipMiddleware, minimum_size=2048, compresslevel=2)
    cache = {}
    lock = threading.Lock()

    @app.middleware("http")
    async def isolated(request: Request, call_next):
        if request.method not in ('GET','HEAD') and request.headers.get('x-ecg-course') != '1':
            return JSONResponse({'detail':'请在本机工作台中操作'}, status_code=403)
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        return response

    def dataset(kind):
        if kind not in CASES and kind not in PUBLIC:
            raise HTTPException(404, '记录不存在')
        with lock:
            if kind not in cache:
                try:
                    if len(cache) >= 2:
                        cache.pop(next(iter(cache)))
                    cache[kind] = process(kind, *inputs(kind))
                except (OSError, KeyError, ValueError) as e:
                    raise HTTPException(422, '记录读取失败，请检查本机数据或切换合成心电') from e
            return cache[kind]

    def checked(kind, ticks):
        if not 1 <= ticks <= (1800 if kind == 'real' else 3000):
            raise HTTPException(422, '该时长超过记录范围')
        return dataset(kind)

    @app.get('/')
    def index():
        return FileResponse(ASSETS / 'index.html')

    @app.get('/assets/{name}')
    def asset(name: str):
        if name not in ('studio.css','studio.js','plots.js','screening.js','standalone.js'):
            raise HTTPException(404)
        return FileResponse(ASSETS / name)

    @app.get('/api/options')
    def options():
        return replay_options(CASES, source_path() is not None)

    @app.get('/api/benchmark')
    def evaluation():
        return benchmarks()

    @app.get('/api/case/{kind}/{ticks}')
    def load(kind: str, ticks: int, fingerprint: str = '', compact: bool = False):
        data = checked(kind, ticks)
        if fingerprint and data['fingerprint'] != fingerprint:
            raise HTTPException(409, '记录数据发生变化，无法按原样回看')
        return JSONResponse(dict(kind=kind, fingerprint=data['fingerprint'],
                                 **traces(data,ticks,compact=compact), **report(data,ticks)))

    @app.get('/api/window/{kind}/{ticks}/{sample}')
    def window(kind: str, ticks: int, sample: int):
        data = checked(kind,ticks)
        if not any(p['r']==sample and p['seen']<=ticks*36 for p in data['peaks']):
            raise HTTPException(404, '当前片段内没有这个已确认心搏')
        return data['detector'].explain(sample)

    @app.get('/api/summary/{kind}/{ticks}')
    def summary(kind: str, ticks: int):
        return report(checked(kind,ticks),ticks)

    @app.post('/api/save/{uid}/{kind}/{ticks}/{planned}')
    def save(uid: UUID, kind: str, ticks: int, planned: int):
        if kind in PUBLIC:
            raise HTTPException(403, '公开数据库仅供回放，不能保存到个人记录')
        if planned not in (600,1800,3000) or ticks > planned or (planned > 1800 and kind=='real'):
            raise HTTPException(422, '计划时长不符')
        data = checked(kind,ticks)
        info = report(data,ticks)
        with closing(sqlite3.connect(db)) as con, con:
            con.execute('INSERT OR IGNORE INTO sessions VALUES (?,?,?,?,?,?,?,?)',
                        (str(uid),datetime.now().astimezone().isoformat(timespec='seconds'),
                         kind,ticks,planned,data['fingerprint'],info['stats']['mean_rate_bpm'],info['quality']))
        return info

    @app.get('/api/history')
    def history():
        with closing(sqlite3.connect(db)) as con:
            con.row_factory = sqlite3.Row
            return [dict(row) for row in con.execute('SELECT * FROM sessions ORDER BY rowid DESC')]

    @app.delete('/api/history/{uid}')
    def remove(uid: UUID):
        with closing(sqlite3.connect(db)) as con, con:
            con.execute('DELETE FROM sessions WHERE id=?',(str(uid),))
        return {'ok':True}
    return app
