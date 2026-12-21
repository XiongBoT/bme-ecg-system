"""Account-owned virtual terminal for localhost. No device credentials or real assignments."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import time
import json
import re
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException, Query

from health_routes import read_trends
from protocol import FS
from .analysis import process, report, synthetic


def active_device(db, owner, code):
    if not db.execute('SELECT 1 FROM users WHERE id=? AND active=1',(owner,)).fetchone():
        raise HTTPException(403,'账号已停用')
    row = db.execute('SELECT * FROM course_devices WHERE owner=? AND code=? AND active=1',
                     (owner, code)).fetchone()
    if not row:
        raise HTTPException(409, '设备绑定已变化，请重新打开模拟设备')
    if not db.execute("""SELECT 1 FROM devices d JOIN device_users g ON g.device_id=d.id
                       WHERE d.id=? AND g.user_id=? AND d.active=1""",(code,owner)).fetchone():
        raise HTTPException(403,'设备授权已撤销')
    return row


def release(db, code):
    if db.execute("""SELECT 1 FROM measurement_requests WHERE device_id=?
                   AND status IN ('queued','accepted','recording','uploading')""",(code,)).fetchone():
        raise HTTPException(409,'请先结束当前测量，保存后再换机或解绑')
    db.execute('UPDATE course_devices SET active=0 WHERE code=?',(code,))
    db.execute('UPDATE devices SET active=0 WHERE id=?',(code,))
    db.execute('DELETE FROM device_users WHERE device_id=?',(code,))
    db.execute('DELETE FROM device_heartbeats WHERE device_id=?',(code,))


def register_device(db, code, who):
    db.execute('INSERT INTO devices VALUES(?,?,1,0,?)',(code,'模拟终端 · '+code[-6:],time.time()))
    db.execute('INSERT OR IGNORE INTO device_users VALUES(?,?)',(code,who))


def check_deleted(db, sid):
    if db.execute('SELECT 1 FROM course_deleted WHERE sid=?', (sid,)).fetchone():
        raise HTTPException(409, '这条记录已永久清理，不能重复上传')


@lru_cache(maxsize=10)
def sample(rate):
    data = process('sim', synthetic(rate)[:60*FS], 3.3)
    return data, report(data, 600)


def add_personal(router, connect, owner, lock, chunk_path, now, insert):
    with closing(connect()) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS course_devices(
            code TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
            active INTEGER NOT NULL, linked TEXT NOT NULL, pending INTEGER NOT NULL);
        CREATE UNIQUE INDEX IF NOT EXISTS course_one_per_account
            ON course_devices(owner) WHERE active=1;
        CREATE TABLE IF NOT EXISTS course_deleted(sid TEXT PRIMARY KEY);
        """)
        # Migrate the old course-only bindings once. Never restore revoked grants.
        with db:
            for row in db.execute("SELECT code,owner FROM course_devices WHERE active=1 AND code NOT IN (SELECT id FROM devices)").fetchall():
                register_device(db,row['code'],row['owner'])

    @router.get('/personal')
    def personal():
        with closing(connect()) as db:
            who = owner()
            device = db.execute('SELECT code,linked,pending FROM course_devices WHERE owner=? AND active=1',
                                (who,)).fetchone()
            rows = db.execute("""SELECT s.id,s.metadata,d.trashed_at,s.sample_count,
                                (SELECT count(*) FROM chunks WHERE session_id=s.id) parts
                                FROM sessions s LEFT JOIN session_details d ON d.session_id=s.id
                                WHERE s.owner_id=? AND json_type(s.metadata,'$.studio')='object' AND s.id LIKE 'play_%'
                                ORDER BY s.created_at DESC""", (who,)).fetchall()
            # ECGRAW01 v2 rows, plus the 20-byte header in each block.
            from protocol import HEADER, ROWS
            total = 0
            trash = []
            for r in rows:
                size = r['sample_count']*ROWS[2].size + r['parts']*HEADER.size
                total += size
                if r['trashed_at']:
                    meta = json.loads(r['metadata'])
                    trash.append(dict(sid=r['id'], date=meta['started_utc'], size=size,
                                      seconds=r['sample_count']/FS, kind=meta['studio']['kind']))
            return dict(device=dict(device) if device else None, total=total, count=len(rows), trash=trash)

    @router.post('/bind/{previous}')
    def bind(previous: str):
        with lock, closing(connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            who = owner()
            if previous == 'new':
                if db.execute('SELECT 1 FROM course_devices WHERE owner=? AND active=1', (who,)).fetchone():
                    raise HTTPException(409, '账号已绑定，请刷新设备状态')
            else:
                active_device(db, who, previous)
                release(db, previous)
            code = 'SIM-' + uuid4().hex[:12].upper()
            register_device(db, code, who)
            db.execute('INSERT INTO course_devices VALUES (?,?,1,?,1)', (code, who, now()))
            return dict(code=code)

    @router.post('/device/{code}/{action}')
    def resolve(code: str, action: Literal['claim','skip','unlink']):
        # The simulated backlog is generated only after confirmation. No public pool
        # of real records is exposed to users of the course workbench.
        who = owner()
        with closing(connect()) as db:
            device = active_device(db, who, code)
        samples = []
        if action == 'claim' and device['pending']:
            linked = datetime.fromisoformat(device['linked'])
            for hours, rate in ((1,76),(3,81),(6,70),(25,75),(55,66),(98,82),(148,73),
                                (24*34,71),(24*67,78),(24*100,68)):
                stamp = (linked-timedelta(hours=hours)).astimezone(timezone.utc).isoformat()
                samples.append((stamp, *sample(rate)))
        with lock, closing(connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            created = []
            try:
                device = active_device(db, who, code)
                if action == 'unlink':
                    release(db, code)
                elif not device['pending']:
                    return dict(added=0)
                else:
                    for stamp, data, info in samples:
                        insert(db, chunk_path, now, 'play_'+uuid4().hex, who, data, 600, info,
                               created, device=code, stamp=stamp)
                    db.execute('UPDATE course_devices SET pending=0 WHERE code=?', (code,))
                db.commit()
            except Exception:
                db.rollback()
                for path in created:
                    path.unlink(missing_ok=True)
                raise
        return dict(added=len(samples))

    @router.get('/trends')
    def trends(period: Literal['day','month','year'], anchor: str,
               utc_offset_minutes: int = Query(default=480, ge=-720, le=840)):
        with closing(connect()) as db:
            return read_trends(db, owner(), period, anchor, utc_offset_minutes, demo=True)

    @router.post('/erase/{sid}')
    def erase(sid: str, confirm: str):
        if not re.fullmatch(r'play_[a-f0-9]{32}', sid) or confirm != sid:
            raise HTTPException(422, '请核对待清理的模拟与回放记录')
        with lock, closing(connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("""SELECT s.id FROM sessions s JOIN session_details d ON d.session_id=s.id
                              WHERE s.owner_id=? AND s.id=? AND json_type(s.metadata,'$.studio')='object' AND json_extract(s.metadata,'$.source') IN ('demo','replay')
                              AND d.trashed_at IS NOT NULL""", (owner(),sid)).fetchone()
            if not row:
                raise HTTPException(404, '请先将本人的模拟与回放记录移入回收站')
            paths = [chunk_path(sid,r[0]) for r in db.execute(
                'SELECT chunk_id FROM chunks WHERE session_id=?', (sid,))]
            # Refuse cleanup of sessions with independent reviews or analyses.
            folder = chunk_path(sid,0).parent
            if folder.resolve()!=folder or any(p.is_symlink() for p in paths):
                raise HTTPException(409, '记录路径异常，请检查本机存储')
            if folder.parent.exists() and any(p != folder for p in folder.parent.iterdir()):
                raise HTTPException(409, '该记录另有分析文件，已保留')
            import sqlite3
            moved = []
            try:
                for table in ('chunks','session_provenance','session_details'):
                    db.execute(f'DELETE FROM {table} WHERE session_id=?', (sid,))
                db.execute('DELETE FROM sessions WHERE id=?', (sid,))
                db.execute('INSERT INTO course_deleted VALUES(?)', (sid,))
                for path in paths:
                    if path.exists():
                        tmp = path.with_suffix('.'+uuid4().hex+'.removed')
                        path.rename(tmp)
                        moved.append((path,tmp))
                db.commit()
            except (OSError,sqlite3.Error) as exc:
                db.rollback()
                for path,tmp in reversed(moved):
                    tmp.rename(path)
                raise HTTPException(409, '记录正被占用或存在关联数据，未清理') from exc
            for _,tmp in moved:
                try:
                    tmp.unlink()
                except OSError as exc:
                    raise HTTPException(500, '索引已移除，部分数据块仍被占用') from exc
            return dict(erased=True)
