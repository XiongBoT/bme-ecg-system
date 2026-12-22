"""Offline conversion tests. Only synthetic users, never the live directory."""
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing
from merge_course_profile import convert, canonical


class ProfileTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ecg = self.root / 'ECG-Workbench-1226/cloud.sqlite'
        self.life = self.root / 'HeartLife-1226/heartlife.db'
        self.old = 'b' * 32
        self.own = canonical('a' * 32)
        self.ecg.parent.mkdir()
        self.life.parent.mkdir()
        with closing(sqlite3.connect(self.ecg)) as db, db:
            db.executescript("""
                CREATE TABLE users(id TEXT PRIMARY KEY, active INT, username TEXT);
                CREATE TABLE sessions(id TEXT, owner_id TEXT);
                CREATE TABLE heartlife_codes(owner_id TEXT);
                CREATE TABLE heartlife_grants(owner_id TEXT,subject_id TEXT,operation_id TEXT,
                   expires_at REAL, audience TEXT, measurement_allowed INT,login_allowed INT);
            """)
            db.execute("INSERT INTO users VALUES(?,1,'tester')", ('a'*32,))
            db.execute("INSERT INTO sessions VALUES('kept',?)", ('a'*32,))
            db.execute("INSERT INTO heartlife_grants VALUES(?,?,?,5000000000,'heartlife',1,0)",
                       ('a'*32,self.old,'c'*32))
        with closing(sqlite3.connect(self.life)) as db, db:
            db.executescript("""
                CREATE TABLE users(id TEXT PRIMARY KEY, account TEXT, status TEXT, roles TEXT, is_demo INT,
                  timezone TEXT,nickname TEXT,bio TEXT);
                CREATE TABLE ecg_links(user_id TEXT REFERENCES users(id), ecg_user_id TEXT, operation_id TEXT,
                  state TEXT, expires_at REAL, measurement_allowed INT);
                CREATE TABLE sessions(user_id TEXT REFERENCES users(id));
                CREATE TABLE journals(user_id TEXT REFERENCES users(id),local_date TEXT,note TEXT,unique(user_id,local_date));
                CREATE TABLE plans(id TEXT PRIMARY KEY,owner_id TEXT REFERENCES users(id),title TEXT);
                CREATE TABLE checkins(plan_id TEXT REFERENCES plans(id));
                CREATE TABLE notifications(recipient_id TEXT REFERENCES users(id));
                CREATE TABLE family_grants(granter_id TEXT REFERENCES users(id),viewer_id TEXT REFERENCES users(id));
            """)
            for uid,name in [(self.old,'old'),(self.own,'@workbench-'+self.own)]:
                db.execute("INSERT INTO users VALUES(?,?,'active','member',0,'Asia/Shanghai',?,'')",
                           (uid,name,'tester' if uid==self.own else 'chosen'))
                db.execute('INSERT INTO plans VALUES(?,?,?)',(uid,uid,name))
                db.execute('INSERT INTO sessions VALUES(?)',(uid,))
            db.execute('INSERT INTO journals VALUES(?,?,?)',(self.old,'2026-12-20','kept'))
            db.execute('INSERT INTO checkins VALUES(?)',(self.old,))
            db.execute("INSERT INTO ecg_links VALUES(?,?,?,'active',5000000000,1)", (self.old,'a'*32,'c'*32))

    def test_preview_commit_and_rerun(self):
        plan=convert(self.root)
        self.assertEqual(plan['plans'],2)
        with closing(sqlite3.connect(self.life)) as db:
            self.assertEqual(db.execute('select count(*) from users').fetchone()[0],2)
        result=convert(self.root,plan['approval'])
        self.assertEqual(result['status'],'merged')
        with closing(sqlite3.connect(self.life)) as db:
            self.assertEqual(db.execute('select id,nickname from users').fetchall(),[(self.own,'chosen')])
            self.assertEqual(db.execute('select user_id,note from journals').fetchall(),[(self.own,'kept')])
            self.assertEqual(db.execute('select distinct owner_id from plans').fetchall(),[(self.own,)])
            self.assertEqual(db.execute('select plan_id from checkins').fetchall(),[(self.old,)])
            self.assertEqual(db.execute('select count(*) from sessions').fetchone()[0],0)
        with closing(sqlite3.connect(self.ecg)) as db:
            self.assertEqual(db.execute('select count(*) from heartlife_grants').fetchone()[0],0)
            self.assertEqual(db.execute('select id from sessions').fetchall(),[('kept',)])
        self.assertEqual(convert(self.root,plan['approval'])['status'],'already-unified')
        self.assertTrue((self.root/result['backup']/'heartlife.db').is_file())

    def test_no_implicit_merge_or_data_loss(self):
        approval=convert(self.root)['approval']
        with self.assertRaises(ValueError):
            convert(self.root,'0'*64)
        for change in ["UPDATE ecg_links SET operation_id='other'",
                       "INSERT INTO journals SELECT '"+self.own+"',local_date,'other' FROM journals",
                       "INSERT INTO family_grants SELECT id,id FROM users",
                       "UPDATE users SET roles='ops'"]:
            with closing(sqlite3.connect(self.life)) as db, db:
                db.execute(change)
            with self.assertRaises(ValueError):
                convert(self.root,approval)
            with closing(sqlite3.connect(self.life)) as db:
                self.assertEqual(db.execute('select count(*) from users').fetchone()[0],2)
            self.setUp()
            approval=convert(self.root)['approval']
