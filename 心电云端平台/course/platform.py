"""Integrate replay with the existing session, auth, export and trash services."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
from threading import Lock
from uuid import UUID
from .personal import add_personal, active_device, check_deleted

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from protocol import FS, HEADER, ROWS, valid
from .insights import SCOPE, coaching
from .public_ecg import PUBLIC, replay_options
from .analysis import BLOCK, CASES, benchmarks, inputs, process, report, source_path, traces

WEB = Path(__file__).parent / 'web'
# Outside the syntax accepted for hardware device IDs. No device key owns these rows.
ORIGIN = '@local-replay'


def encode_rows(samples, mode):
    fmt = ROWS[2]
    for start in range(0, len(samples), FS*10):
        stop = min(start+FS*10, len(samples))
        raw = bytearray(HEADER.pack(b'ECGRAW01',2,fmt.size,FS,stop-start))
        for i in range(start,stop):
            raw.extend(fmt.pack(i,0,i,i%256,int(samples[i]),0,mode))
        yield start,stop,bytes(raw)


def insert_session(db, chunk_path, now, sid, owner, data, plan, info, created, *, device=None, stamp=None, started=None, archived=False, interrupted=False):
    """Within the platform's write lock and transaction, materialize only the played prefix."""
    check_deleted(db,sid)
    kind = data['kind']
    if kind in PUBLIC:
        raise HTTPException(403, '禁止将公开心电写入个人记录')
    ticks = info['ticks']
    existing = db.execute('SELECT metadata,owner_id FROM sessions WHERE id=?',(sid,)).fetchone()
    if existing:
        old = json.loads(existing['metadata']).get('studio',{})
        if (existing['owner_id'] != owner or old.get('archived',False)!=archived or
                old.get('interrupted',False)!=interrupted or old.get('device') != device or (old.get('kind'),old.get('planned'),old.get('ticks'),
                old.get('fingerprint')) != (kind,plan,ticks,data['fingerprint'])):
            raise HTTPException(409,'保存请求与原记录不一致')
        if db.execute('SELECT 1 FROM session_details WHERE session_id=? AND trashed_at IS NOT NULL',(sid,)).fetchone():
            raise HTTPException(409,'该记录已移入回收站，请先恢复')
        return
    n = ticks*BLOCK
    real = kind == 'real'
    when = now()
    saved = dict(device=device,example=bool(stamp),kind=kind,ticks=ticks,planned=plan,fingerprint=data['fingerprint'],
                 quality=info['quality'],rate=info['stats']['mean_rate_bpm'],
                 counts=info['counts'],matched=info['matched'],peaks=len(info['peaks']))
    if interrupted:
        saved['interrupted']=True
    if archived:
        saved['archived']=True
    meta = dict(source='replay' if real else 'demo',sample_rate_hz=FS,vref_v=data['vref'],
                started_utc=stamp or started or when,source_status='complete',studio=saved)
    db.execute('''INSERT INTO sessions(id,metadata,created_at,received_at,sample_count,
               valid_count,complete,owner_id,ingest_device_id) VALUES(?,?,?,?,?,?,1,?,?)''',
               (sid,json.dumps(meta),when,when,n,n,owner,device or ORIGIN))
    note = '提前结束' if ticks < plan else '完整片段'
    if interrupted:
        note='服务中断，已保留确认片段'
    if archived:
        note='电脑归档 · '+note
    db.execute('INSERT INTO session_details(session_id,name,note) VALUES(?,?,?)',
               (sid,CASES[kind]+' · '+str(ticks/10)+' 秒',note+' · 不计入个人趋势'))
    provenance = dict(kind='historical' if real else 'unknown',clock_status='unknown',
                      note='历史模拟记录，日期按模拟时间显示。' if stamp else
                      '来自电脑的模拟测量，保留原测量时间。' if archived else
                      '合成信号，时间为模拟测量开始时间。' if started else
                      '时间为本机回放保存时间，非原始采集时间。')
    db.execute('INSERT INTO session_provenance VALUES(?,?,?)',(sid,json.dumps(provenance),when))
    for idx,(start,stop,raw) in enumerate(encode_rows(data['raw'][:n],0 if real else 1)):
        digest = hashlib.sha256(raw).hexdigest()
        desc = dict(sha256=digest,sample_count=stop-start,first_sample_id=start,
                    last_sample_id=stop-1,received_first_utc=when,received_last_utc=when)
        target = chunk_path(sid,idx)
        target.parent.mkdir(parents=True,exist_ok=True)
        try:
            with target.open('xb') as f:
                created.append(target)
                f.write(raw)
        except FileExistsError:
            # A crashed transaction may have left an identical chunk on disk.
            if target.is_symlink() or target.stat().st_size!=len(raw) or target.read_bytes()!=raw:
                raise
        db.execute('INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?)',
                   (sid,idx,digest,stop-start,start,stop-1,stop-start,json.dumps(desc,sort_keys=True)))


def add_studio(app,connect,identity,write_lock,chunk_path,find_session,read_rows,now,*,allow_private_example=True):
    def owner():
        who = identity()
        if who['kind'] != 'user':
            raise HTTPException(403,'需要个人账号')
        return who['id']

    # One local owner for the private example. Self-registration never grants access
    # to other accounts' records. No bundled real CSV or browser-provided file paths.
    def can_use_example():
        if not allow_private_example:
            return False
        with closing(connect()) as db:
            row=db.execute("SELECT value FROM settings WHERE name='studio_example_owner'").fetchone()
            return bool(row and row[0]==owner() and source_path())

    router = APIRouter(prefix='/api/studio',dependencies=[Depends(owner)])
    add_personal(router,connect,owner,write_lock,chunk_path,now,insert_session)
    if allow_private_example:
        from .drafts import add_drafts
        add_drafts(app, router, owner)
    compute = Lock()
    cache = {}
    last = {}

    @app.get('/studio-assets/{name}')
    def assets(name: str):
        if name not in ('studio.js','plots.js','screening.js','studio.css','personal.js'):
            raise HTTPException(404)
        return FileResponse(WEB/name)

    @router.get('/view')
    def template():
        html=(WEB/'index.html').read_text(encoding='utf8')
        return {'html':html.split('<body>',1)[1].split('</body>',1)[0]}

    @router.get('/options')
    def options():
        return replay_options(CASES, can_use_example())

    @router.get('/benchmark')
    def evaluation():
        return benchmarks()

    def checked(kind,ticks):
        if (kind not in CASES and kind not in PUBLIC) or (kind=='real' and not can_use_example()):
            raise HTTPException(404,'没有可用的记录')
        if not 1<=ticks<=(1800 if kind=='real' else 3000):
            raise HTTPException(422,'片段长度超出范围')
        with compute:
            if kind not in cache:
                try:
                    # The detector retains full per-sample state. Bound the live set.
                    if len(cache) >= 2:
                        cache.pop(next(iter(cache)))
                    cache[kind]=process(kind,*inputs(kind))
                except (ValueError,KeyError,OSError) as error:
                    raise HTTPException(422,'无法读取该记录，请选择合成心电') from error
            return cache[kind]

    def require_consent(payload):
        if (set(payload) != {'consent', 'target', 'scope'} or payload['consent'] is not True
                or payload['scope'] != SCOPE
                or not isinstance(payload['target'], str) or not payload['target']):
            raise HTTPException(403, '需要本次解读授权')

    def replay_report(kind, data, ticks):
        result = report(data, ticks)
        if kind in PUBLIC:
            result = dict(result, insight=coaching(result, 'public', record_id=f'catalog:{owner()}:{kind}:{ticks}'))
        return result

    @router.post('/summary/{kind}/{ticks}/coaching')
    def public_coach(kind:str, ticks:int, payload:dict):
        require_consent(payload)
        if kind not in PUBLIC:
            raise HTTPException(403, '仅限公开回放')
        summary = report(checked(kind, ticks), ticks)
        return coaching(summary, 'public', True, payload['target'], record_id=f'catalog:{owner()}:{kind}:{ticks}')

    @router.get('/case/{kind}/{ticks}')
    def case(kind:str,ticks:int,compact:bool=False):
        data=checked(kind,ticks)
        return JSONResponse(dict(kind=kind,**traces(data,ticks,compact=compact),**replay_report(kind,data,ticks)))

    @router.get('/summary/{kind}/{ticks}')
    def partial(kind:str,ticks:int):
        return replay_report(kind,checked(kind,ticks),ticks)

    def decision(data,ticks,sample):
        if not any(p['r']==sample and p['seen']<=ticks*BLOCK for p in data['peaks']):
            raise HTTPException(404,'当前片段未确认这个心搏')
        return data['detector'].explain(sample)

    @router.get('/window/{kind}/{ticks}/{sample}')
    def window(kind:str,ticks:int,sample:int):
        return decision(checked(kind,ticks),ticks,sample)

    @router.post('/save/{uid}/{kind}/{ticks}/{planned}')
    def save(uid:UUID,kind:str,ticks:int,planned:int,device:str|None=None):
        if kind in PUBLIC:
            raise HTTPException(403, '公开数据库仅供回放，不能保存到个人记录')
        if planned not in (600,1800,3000) or ticks>planned or (kind=='real' and planned>1800):
            raise HTTPException(422,'计划时长不符')
        data=checked(kind,ticks)
        result=report(data,ticks)
        sid='play_'+uid.hex
        with write_lock,closing(connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            created = []
            try:
                if device:
                    active_device(db,owner(),device)
                insert_session(db,chunk_path,now,sid,owner(),data,planned,result,created,device=device)
                db.commit()
            except Exception:
                db.rollback()
                # Never remove pre-existing chunks on a failed retry.
                for path in created:
                    path.unlink(missing_ok=True)
                raise
        return dict(session_id=sid,**result)

    def saved(sid):
        # Recheck ownership/availability on every request, including cache hits.
        with closing(connect()) as db:
            db.execute('BEGIN')
            row=find_session(db,sid,active=True)
            meta=json.loads(row['metadata'])
            n=row['sample_count']
            if not row['complete'] or not 0<n<=300*FS or meta['source'] not in ('demo','replay','serial'):
                raise HTTPException(409,'专业分析适用于已完成、时长不超过五分钟的短记录')
            chunks=db.execute('SELECT * FROM chunks WHERE session_id=? ORDER BY chunk_id',(sid,)).fetchall()
            rows=[p for chunk in chunks for p in read_rows(sid,chunk)]
        if len(rows)!=n or any(not valid(p) or p[0]!=i or p[1]!=rows[0][1] or p[5] & 28
                              or p[6]!=rows[0][6] for i,p in enumerate(rows)):
            raise HTTPException(409,'包含断点、切换或无效采样，请使用原记录的分段波形与质量报告')
        s=meta.get('studio',{})
        if meta['source']!='demo' and rows[0][6]!=0:
            raise HTTPException(409,'该记录未标明实采模式，请使用基础报告')
        kind=s.get('kind','sim' if meta['source']=='demo' else 'real')
        key=(owner(),sid,tuple(c['sha256'] for c in chunks))
        with compute:
            if key not in last:
                data=process(kind,np.array([p[4] for p in rows]),meta['vref_v'])
                last.clear()
                last[key]=data
            return last[key],meta

    def guidance(sid, data, meta, summary, target=None):
        source = meta['source']
        kind = 'real' if source == 'serial' and data['kind'] == 'real' else (
            data['kind'] if source == 'demo' and data['kind'] in ('sim', 'flat') else 'replay')
        return coaching(dict(summary, seconds=len(data['raw'])/FS), kind, target is not None,
                        target, record_id=sid)

    @router.get('/record/{sid}')
    def record(sid:str,compact:bool=False):
        data,meta=saved(sid)
        ticks=len(data['frames'])
        s=meta.get('studio')
        previous=None
        if s and (s.get('device') or s.get('archived')) and data['kind'] in ('sim','flat'):
            with closing(connect()) as db:
                row=db.execute("""SELECT metadata FROM sessions x
                    LEFT JOIN session_details d ON d.session_id=x.id
                    WHERE x.owner_id=? AND x.complete=1 AND d.trashed_at IS NULL
                      AND json_extract(metadata,'$.source')='demo'
                      AND json_extract(metadata,'$.studio.kind')=?
                      AND json_extract(metadata,'$.studio.example')=0
                      AND (json_extract(metadata,'$.studio.device') IS NOT NULL
                           OR json_extract(metadata,'$.studio.archived')=1)
                      AND julianday(json_extract(metadata,'$.started_utc'))<julianday(?)
                    ORDER BY julianday(json_extract(metadata,'$.started_utc')) DESC LIMIT 1""",
                    (owner(),data['kind'],meta['started_utc'])).fetchone()
            if row:
                prior=json.loads(row['metadata'])
                old=prior['studio']
                previous=dict(seconds=old['ticks']/10,quality=old['quality'],stamp=prior['started_utc'])
        summary = report(data,ticks)
        return JSONResponse(dict(insight=guidance(sid,data,meta,summary),previous=previous,interrupted=bool(s and s.get('interrupted')),
                    kind=data['kind'],label=CASES[data['kind']],planned=s['planned'] if s else ticks,
                    stamp=meta['started_utc'],original=not bool(s),origin=meta['source'],
                    **traces(data,ticks,compact=compact),**summary))

    @router.post('/record/{sid}/coaching')
    def coach(sid:str, payload:dict):
        require_consent(payload)
        data, meta = saved(sid)
        return guidance(sid, data, meta, report(data,len(data['frames'])), payload['target'])

    @router.get('/record/{sid}/window/{sample}')
    def saved_window(sid:str,sample:int):
        data,_=saved(sid)
        return decision(data,len(data['frames']),sample)

    from .terminal import Simulator
    app.state.simulator = Simulator(connect, write_lock, chunk_path, now, checked, insert_session)
    app.state.simulator.install(router, owner)
    if allow_private_example:
        from .exchange import Outbox
        app.state.outbox=Outbox(router,owner,connect)
    else:
        from .exchange import install_inbox
        install_inbox(app,router,owner,connect,write_lock,checked,insert_session,chunk_path,now)
    app.include_router(router)
