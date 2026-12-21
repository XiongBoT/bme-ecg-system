"""One-way, session-scoped archive of confirmed synthetic measurements.

No login cookies, raw samples, real replays, device keys or notes cross workspaces.
Only the source recipe is transferred. The receiving server rebuilds and verifies it.
"""
from contextlib import closing
from datetime import datetime, timezone
import http.client
import json
import logging
import secrets
from threading import Event, RLock, Thread
import time
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from auth_store import COOKIE, digest
from .analysis import report

HOST = '62.234.150.104'
REDEEM = '/api/studio-transfer/redeem'
ACCEPT = '/api/studio-transfer/accept'
DENIED = '授权无效或已过期，请在云端重新生成连接码'
LOG = logging.getLogger(__name__)


class Code(BaseModel):
    model_config = ConfigDict(extra='forbid')
    code: str = Field(pattern=r'^[A-Za-z0-9_-]{32}$')


class Confirm(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ticket: str
    history: bool = False


class Recipe(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    sid: str = Field(pattern=r'^play_[a-f0-9]{32}$')
    kind: Literal['sim','flat']
    ticks: int = Field(ge=1,le=3000)
    planned: Literal[600,1800,3000]
    started: str = Field(max_length=50)
    interrupted: bool = False
    fingerprint: str = Field(pattern=r'^[a-f0-9]{64}$')


def account(db, owner, session):
    row=db.execute("""SELECT u.username,b.expires FROM browser_sessions b
                      JOIN users u ON u.id=b.user_id WHERE u.active=1 AND b.expires>?
                      AND b.token_hash=? AND u.id=?""",(time.time(),session,owner)).fetchone()
    if not row:
        raise HTTPException(403,DENIED)
    return row


def install_inbox(app,router,owner,connect,lock,checked,insert,chunk_path,now):
    with closing(connect()) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS course_inbox(
            owner TEXT PRIMARY KEY, session TEXT NOT NULL, code TEXT UNIQUE,
            expires REAL NOT NULL, permission TEXT UNIQUE);
        """)

    @router.post('/archive/code')
    def issue(request: Request):
        uid=owner()
        session=digest(request.cookies.get(COOKIE,''))
        code=secrets.token_urlsafe(24)
        with closing(connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            account(db,uid,session)
            db.execute('INSERT OR REPLACE INTO course_inbox VALUES(?,?,?,?,NULL)',
                       (uid,session,digest(code),time.time()+300))
        return dict(code=code)

    @router.post('/archive/revoke')
    def revoke():
        with closing(connect()) as db, db:
            db.execute('DELETE FROM course_inbox WHERE owner=?',(owner(),))
        return dict(ok=True)

    @router.get('/archive')
    def inbox():
        with closing(connect()) as db:
            linked=db.execute("""SELECT 1 FROM course_inbox i JOIN browser_sessions b
                  ON i.session=b.token_hash AND i.owner=b.user_id
                  WHERE i.permission IS NOT NULL AND i.owner=? AND b.expires>?""",
                  (owner(),time.time())).fetchone()
            return dict(cloud=True,linked=bool(linked))

    def lookup(db,request):
        key=request.headers.get('x-ecg-archive','')
        if not key or len(key)>80:
            raise HTTPException(403,DENIED)
        if request.url.path==REDEEM:
            row=db.execute('SELECT * FROM course_inbox WHERE code=? AND expires>?',
                           (digest(key),time.time())).fetchone()
        else:
            row=db.execute('SELECT * FROM course_inbox WHERE permission=?',(digest(key),)).fetchone()
        if not row:
            raise HTTPException(403,DENIED)
        return row,account(db,row['owner'],row['session'])

    @app.post(REDEEM)
    def redeem(request: Request):
        with closing(connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row,user=lookup(db,request)
            permission=secrets.token_urlsafe(32)
            db.execute('UPDATE course_inbox SET code=NULL,permission=? WHERE owner=?',
                       (digest(permission),row['owner']))
            return dict(destination=row['owner'],name=user['username'],permission=permission,
                        expires=user['expires'])

    @app.post(ACCEPT)
    def accept(data: Recipe,request: Request):
        with closing(connect()) as db:
            lookup(db,request)
        try:
            stamp=datetime.fromisoformat(data.started)
            if stamp.tzinfo is None or stamp.timestamp()>time.time()+600 or stamp.year<2000:
                raise ValueError()
        except (ValueError,OverflowError,OSError):
            raise HTTPException(422,'测量时间无效，请检查电脑时钟')
        if data.ticks>data.planned:
            raise HTTPException(422,'测量片段超过计划时长')
        signal=checked(data.kind,data.planned)
        if signal['fingerprint']!=data.fingerprint:
            raise HTTPException(409,'两端的合成信号版本不同')
        info=report(signal,data.ticks)
        created=[]
        with lock,closing(connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            row,_=lookup(db,request)
            previous=db.execute('SELECT metadata,owner_id FROM sessions WHERE id=?',(data.sid,)).fetchone()
            if previous:
                if (previous['owner_id']!=row['owner'] or
                        json.loads(previous['metadata'])['started_utc']!=stamp.astimezone(timezone.utc).isoformat()):
                    raise HTTPException(409,'记录编号已使用')
            try:
                insert(db,chunk_path,now,data.sid,row['owner'],signal,data.planned,info,created,
                       started=stamp.astimezone(timezone.utc).isoformat(),archived=True,interrupted=data.interrupted)
                db.commit()
            except Exception:
                db.rollback()
                for path in created:
                    path.unlink(missing_ok=True)
                raise
        return dict(sid=data.sid,owner=row['owner'],ticks=data.ticks)


def post(path,key,payload):
    # Fixed endpoint, normal HTTPS verification, no redirects or browser cookies.
    with closing(http.client.HTTPSConnection(HOST,timeout=12)) as conn:
        conn.request('POST',path,json.dumps(payload),{'X-ECG-Archive':key,'Content-Type':'application/json'})
        resp=conn.getresponse()
        if resp.status in (401,403):
            raise HTTPException(403,DENIED)
        if resp.status==404:
            raise HTTPException(503,'云端尚未开启归档服务，电脑记录仍保留')
        if resp.status in (409,422):
            raise HTTPException(409,'云端记录冲突或版本不同，请检查原记录和系统时间')
        if resp.status!=200:
            raise OSError('service unavailable')
        return json.loads(resp.read(4096))


# Completed tasks themselves are the durable outbox. A receipt is written only
# after acknowledgement, so interrupted replies reuse exactly the same id.
ELIGIBLE = """
  FROM measurement_requests m
  JOIN sessions s ON s.id=m.session_id AND s.owner_id=m.owner_id
  JOIN measurement_control c ON c.mid=m.id
  LEFT JOIN session_details d ON d.session_id=s.id
  WHERE m.status='completed' AND c.simulation IN ('sim','flat')
    AND s.complete=1 AND s.id=('play_'||m.id) AND d.trashed_at IS NULL
    AND json_extract(s.metadata,'$.source')='demo'
    AND json_extract(s.metadata,'$.studio.kind')=c.simulation
    AND json_extract(s.metadata,'$.studio.example')=0 AND m.owner_id=?
    AND m.created_at>=? AND NOT EXISTS(
        SELECT 1 FROM course_sent r WHERE r.sid=s.id AND r.destination=?)
"""


BLOCKED = """EXISTS(SELECT 1 FROM course_blocked b WHERE b.sid=s.id AND b.destination=?)"""


class Outbox:
    def __init__(self,router,owner,connect):
        self.connect=connect
        self.remote=post
        self.lock=RLock()
        self.stop=Event()
        self.active={}
        self.pending={}
        self.errors={}
        self.delay={}
        with closing(connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS course_links(
                    owner TEXT PRIMARY KEY, destination TEXT NOT NULL,
                    name TEXT NOT NULL, since REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS course_blocked(
                    sid TEXT NOT NULL, destination TEXT NOT NULL, PRIMARY KEY(sid,destination));
                CREATE TABLE IF NOT EXISTS course_sent(
                    sid TEXT NOT NULL, destination TEXT NOT NULL, sent REAL NOT NULL,
                    PRIMARY KEY(sid,destination));
            """)

        @router.post('/archive/preview')
        def preview(payload:Code,request:Request):
            uid=owner()
            try:
                info=self.remote(REDEEM,payload.code,{})
                ticket=secrets.token_urlsafe(24)
                session=digest(request.cookies.get(COOKIE,''))
                grant=dict(dest=info['destination'],name=info['name'],key=info['permission'],
                           expires=min(time.time()+300,info['expires']),ticket=ticket,session=session)
            except (OSError,ValueError,KeyError,http.client.HTTPException):
                raise HTTPException(503,'暂时无法连接云端，请检查网络后重试')
            with self.lock:
                self.pending[uid]=grant
            return dict(ticket=ticket,name=grant['name'])

        @router.post('/archive/confirm')
        def confirm(payload:Confirm,request:Request):
            uid=owner()
            with self.lock,closing(connect()) as db,db:
                grant=self.pending.get(uid)
                if (not grant or grant['expires']<time.time() or grant['ticket']!=payload.ticket or
                        grant['session']!=digest(request.cookies.get(COOKIE,''))):
                    raise HTTPException(409,'确认已过期，请重新连接')
                db.execute('BEGIN IMMEDIATE')
                account(db,uid,grant['session'])
                old=db.execute('SELECT * FROM course_links WHERE owner=?',(uid,)).fetchone()
                if old and old['destination']!=grant['dest']:
                    raise HTTPException(409,'请先断开原账号，再确认新账号')
                since=0 if payload.history else old['since'] if old else time.time()
                db.execute('INSERT OR REPLACE INTO course_links VALUES(?,?,?,?)',
                           (uid,grant['dest'],grant['name'],since))
                db.commit()
                self.active[uid]=self.pending.pop(uid)
                self.reset(uid)
            return dict(ok=True)

        @router.post('/archive/revoke')
        def unlink():
            uid=owner()
            with self.lock,closing(connect()) as db,db:
                self.active.pop(uid,None)
                self.pending.pop(uid,None)
                self.reset(uid)
                db.execute('DELETE FROM course_links WHERE owner=?',(uid,))
            return dict(ok=True)

        @router.post('/archive/retry')
        def retry():
            uid=owner()
            with self.lock,closing(connect()) as db, db:
                db.execute("""DELETE FROM course_blocked WHERE destination=(
                    SELECT destination FROM course_links WHERE owner=?)
                    AND sid IN (SELECT id FROM sessions WHERE owner_id=?)""",(uid,uid))
                self.reset(uid)
            return dict(ok=True)

        @router.get('/archive')
        def status():
            uid=owner()
            with self.lock,closing(connect()) as db:
                link=db.execute('SELECT * FROM course_links WHERE owner=?',(uid,)).fetchone()
                if not link:
                    return dict(cloud=False,linked=False)
                args=(uid,link['since'],link['destination'])
                pending=db.execute('SELECT COUNT(*) '+ELIGIBLE,args).fetchone()[0]
                blocked=db.execute('SELECT COUNT(*) '+ELIGIBLE+' AND '+BLOCKED,
                                   (*args,link['destination'])).fetchone()[0]
                sent=db.execute("""SELECT COUNT(*) FROM course_sent r JOIN sessions s ON s.id=r.sid
                             WHERE s.owner_id=? AND r.destination=?""",(uid,link['destination'])).fetchone()[0]
                return dict(cloud=False,linked=uid in self.active,name=link['name'],pending=pending,
                            sent=sent,blocked=blocked,message=self.errors.get(uid,''))

    def reset(self,uid):
        self.errors.pop(uid,None)
        self.delay.pop(uid,None)

    def start(self):
        self.stop.clear()
        self.thread=Thread(target=self.run,name='ecg-archive',daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join()
        self.active.clear()
        self.pending.clear()

    def run(self):
        while not self.stop.wait(1):
            try:
                self.step()
            except Exception:
                LOG.exception('云端归档暂停，等待下次检查')

    def step(self):
        with self.lock:
            grants=list(self.active.items())
        for uid,grant in grants:
            if self.stop.is_set() or self.delay.get(uid,(0,0))[0]>time.monotonic():
                continue
            try:
                self.send_one(uid,grant)
            except (HTTPException,OSError,ValueError,http.client.HTTPException) as exc:
                with self.lock:
                    if self.active.get(uid) is not grant:
                        continue
                    if isinstance(exc,HTTPException) and exc.status_code==403:
                        self.active.pop(uid,None)
                        self.errors[uid]=DENIED
                    else:
                        delay=min(120,max(3,self.delay.get(uid,(0,0))[1]*2))
                        self.delay[uid]=(time.monotonic()+delay,delay)
                        self.errors[uid]=exc.detail if isinstance(exc,HTTPException) else '网络中断，记录保留在电脑，将自动重试'

    def send_one(self,uid,grant):
        with self.lock,closing(self.connect()) as db:
            if self.active.get(uid) is not grant:
                return
            account(db,uid,grant['session'])
            link=db.execute('SELECT * FROM course_links WHERE owner=?',(uid,)).fetchone()
            if not link or link['destination']!=grant['dest']:
                return
            row=db.execute('SELECT s.id,s.metadata '+ELIGIBLE+' AND NOT '+BLOCKED+
                           ' ORDER BY m.created_at LIMIT 1',
                           (uid,link['since'],grant['dest'],grant['dest'])).fetchone()
            if not row:
                return
            meta=json.loads(row['metadata'])
            studio=meta['studio']
            payload=dict(sid=row['id'],started=meta['started_utc'],
                         **{k:studio[k] for k in ('kind','planned','ticks','fingerprint')})
            if studio.get('interrupted'):
                payload['interrupted']=True
        try:
            result=self.remote(ACCEPT,grant['key'],payload)
        except HTTPException as error:
            if error.status_code not in (409,422):
                raise
            with self.lock,closing(self.connect()) as db,db:
                db.execute('INSERT OR IGNORE INTO course_blocked VALUES(?,?)',(row['id'],grant['dest']))
            return
        if result!=dict(sid=row['id'],owner=grant['dest'],ticks=studio['ticks']):
            raise ValueError('unconfirmed')
        with self.lock,closing(self.connect()) as db,db:
            db.execute('INSERT OR IGNORE INTO course_sent VALUES(?,?,?)',(row['id'],grant['dest'],time.time()))
            if self.active.get(uid) is grant:
                self.reset(uid)
