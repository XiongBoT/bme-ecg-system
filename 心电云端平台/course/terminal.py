"""A software terminal on the same grant, task and recording tables as hardware."""
from contextlib import closing
from datetime import datetime, timezone
import json
import logging
from threading import Event, Thread
import time

from fastapi import HTTPException
from .analysis import report
from .personal import active_device

LOG = logging.getLogger(__name__)
TASK = """SELECT m.*, c.simulation, c.started, c.stop_at FROM measurement_requests m
          JOIN measurement_control c ON c.mid=m.id WHERE c.simulation IN ('sim','flat') """
ACTIVE = " AND m.status IN ('queued','accepted','recording','uploading')"


def elapsed(row, at):
    if row['started'] is None:
        return 0
    end = row['stop_at'] if row['stop_at'] is not None else at
    return min(row['duration_s']*10, max(1, int((end-row['started'])*10)))


class Simulator:
    def __init__(self, connect, lock, chunk_path, now, checked, insert):
        self.connect, self.lock, self.chunk_path = connect, lock, chunk_path
        self.now, self.checked, self.insert = now, checked, insert
        self.shutdown = Event()
        with closing(connect()) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS course_interruptions(mid TEXT PRIMARY KEY)')

    def ready(self, db, code, owner):
        if not db.execute('SELECT 1 FROM course_devices WHERE code=?',(code,)).fetchone():
            return False
        active_device(db, owner, code)
        if not db.execute(TASK + ACTIVE + ' AND m.device_id=?',(code,)).fetchone():
            self.beat(db, code, owner, False)
        return True

    @staticmethod
    def beat(db, code, owner, busy):
        info = dict(state='recording' if busy else 'standby', remote_ready=not busy,
                    owner_id=owner, signal_state='unknown', signal_text='软件模拟终端',
                    session_id=None, received=0, saved=0, upload_phase='idle',pending_uploads=0)
        db.execute('INSERT OR REPLACE INTO device_heartbeats VALUES(?,?,?)',
                   (code,time.time(),json.dumps(info)))

    def describe(self, items, who):
        with closing(self.connect()) as db:
            for item in items:
                did = item['device_id']
                if not db.execute('SELECT 1 FROM course_devices WHERE code=? AND owner=? AND active=1',
                                  (did,who['id'])).fetchone():
                    continue
                busy = db.execute(TASK + ACTIVE + ' AND m.device_id=?',(did,)).fetchone()
                if item['active']:
                    count = elapsed(busy,time.time())*36 if busy else 0
                    item.update(simulated=True, connection='online', remote_ready=not busy,
                                state='recording' if busy else 'standby', signal_text='软件模拟终端',
                                received=count, saved=0, session_id=busy['session_id'] if busy else None)

    def recover(self):
        # A stopped service cannot have collected samples. Freeze the last
        # confirmed checkpoint, or keep the user's explicit earlier stop.
        with self.lock, closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            for task in db.execute(TASK+ACTIVE).fetchall():
                mid=task['id']
                if task['started'] is None:
                    db.execute("""UPDATE measurement_requests SET status='failed', updated_at=?,
                              message='服务重启，测量尚未开始，请重新发起' WHERE id=?""",(time.time(),mid))
                    self.beat(db,task['device_id'],task['owner_id'],False)
                elif task['status']=='recording' and task['stop_at'] is None:
                    db.execute('INSERT OR IGNORE INTO course_interruptions VALUES(?)',(mid,))
                    db.execute('UPDATE measurement_control SET stop_at=? WHERE mid=?',
                               (max(task['started'],task['updated_at']),mid))
                if task['started'] is not None:
                    db.execute('UPDATE measurement_requests SET updated_at=? WHERE id=?',(time.time(),mid))

    def start(self):
        self.recover()
        self.shutdown.clear()
        self.thread = Thread(target=self.run, name='ecg-simulator', daemon=True)
        self.thread.start()

    def close(self):
        self.shutdown.set()
        self.thread.join()

    def run(self):
        while not self.shutdown.is_set():
            try:
                self.step()
            except Exception:
                LOG.exception('模拟终端暂时不可用，稍后重试')
                self.shutdown.wait(2)
            self.shutdown.wait(.3)

    def step(self):
        with closing(self.connect()) as db:
            tasks = db.execute(TASK+ACTIVE+' ORDER BY m.created_at').fetchall()
        for task in tasks:
            if self.shutdown.is_set():
                return
            if (task['status']=='recording' and task['stop_at'] is None
                    and elapsed(task,time.time())<task['duration_s']*10):
                now=time.time()
                if now-task['updated_at']>=1:
                    with self.lock, closing(self.connect()) as db, db:
                        db.execute("""UPDATE measurement_requests SET updated_at=?
                                      WHERE id=? AND status='recording' AND updated_at=?""",
                                   (now,task['id'],task['updated_at']))
                continue
            try:
                self.advance(task)
            except Exception:
                LOG.exception('无法完成模拟测量')
                with self.lock, closing(self.connect()) as db, db:
                    db.execute("""UPDATE measurement_requests SET status='failed',updated_at=?,
                                  message='模拟测量未保存，请核对设备授权和存储空间后重试'
                                  WHERE id=? AND status IN ('queued','accepted','recording','uploading')""",
                               (time.time(),task['id']))
                    self.beat(db, task['device_id'],task['owner_id'],False)

    def advance(self, task):
        mid, code, user = task['id'],task['device_id'],task['owner_id']
        planned = task['duration_s']*10
        if task['status']=='queued':
            with self.lock, closing(self.connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                active_device(db,user,code)
                if not db.execute("""UPDATE measurement_requests SET status='accepted',
                        message='终端正在准备用于演示的信号', updated_at=? WHERE id=? AND status='queued'""",
                        (time.time(),mid)).rowcount:
                    return
                self.beat(db,code,user,True)
        # Compute once per source, outside the database transaction. Both clients
        # display the same clock and only the confirmed prefix is materialized.
        data = self.checked(task['simulation'],planned)
        with self.lock, closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute(TASK+ACTIVE+' AND m.id=?',(mid,)).fetchone()
            if not row:
                return
            active_device(db,user,code)
            if row['started'] is None:
                if row['stop_at'] is not None:
                    db.execute("UPDATE measurement_requests SET status='failed',message='已取消，尚未采集' WHERE id=?",(mid,))
                    self.beat(db,code,user,False)
                    return
                now=time.time()
                db.execute('UPDATE measurement_control SET started=? WHERE mid=?',(now,mid))
                db.execute("""UPDATE measurement_requests SET status='recording',updated_at=?,
                              message='模拟测量中，可在任一端结束' WHERE id=?""",(now,mid))
                return
            ticks=elapsed(row,time.time())
            if ticks<planned and row['stop_at'] is None:
                return
            sid='play_'+mid
            db.execute("""UPDATE measurement_requests SET status='uploading',message='正在保存实际片段',
                          session_id=?,updated_at=? WHERE id=?""",(sid,time.time(),mid))
        info=report(data,ticks)
        with self.lock, closing(self.connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            active_device(db,user,code)
            created=[]
            try:
                interrupted=bool(db.execute('SELECT 1 FROM course_interruptions WHERE mid=?',(mid,)).fetchone())
                self.insert(db,self.chunk_path,self.now,sid,user,data,planned,info,created,device=code,interrupted=interrupted,
                            started=datetime.fromtimestamp(row['started'],timezone.utc).isoformat())
                db.execute("""UPDATE measurement_requests SET status='completed',updated_at=?,message=?
                              WHERE id=?""",(time.time(),'服务中断，已保存上次确认的片段' if interrupted else
                                       '提前结束，已保存实际片段' if ticks<planned else '测量结束，记录已保存',mid))
                self.beat(db,code,user,False)
                db.commit()
            except Exception:
                db.rollback()
                for path in created:
                    path.unlink(missing_ok=True)
                raise

    def install(self, router, owner):
        @router.get('/live/{mid}')
        def live(mid: str):
            with closing(self.connect()) as db:
                row=db.execute(TASK+' AND m.id=? AND m.owner_id=?',(mid,owner())).fetchone()
                if not row:
                    raise HTTPException(404,'未找到该账号的测量')
                return dict(id=mid,device=row['device_id'],kind=row['simulation'],planned=row['duration_s']*10,
                            ticks=elapsed(row,time.time()),status=row['status'],message=row['message'],
                            session_id=row['session_id'],stopping=row['stop_at'] is not None)
