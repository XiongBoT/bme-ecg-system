"""Real isolated FastAPI workspaces connected through an in-process transport."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from course.__main__ import workbench
from course.exchange import ACCEPT, REDEEM
from server import create_app


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.local=workbench(self.root/'local')
        with patch.dict(os.environ,ECG_DEPLOYMENT='cloud',ECG_PERSONAL_WORKSPACE='1'):
            self.cloud=create_app(self.root/'remote',auth_enabled=True,cookie_secure=True)
        self.a=self.login(self.local,'desktop')
        self.b=self.login(self.cloud,'recipient')
        self.transport=TestClient(self.cloud,base_url='https://cloud.example')
        self.addCleanup(self.transport.close)
        self.sent=[]
        self.worker=self.local.state.outbox
        self.worker.remote=self.forward
        self.device=self.a.post('/api/studio/bind/new').json()['code']
        self.path='/api/studio/archive'

    def login(self,app,name):
        pw=uuid4().hex
        app.state.auth.create_user(name,pw,False)
        client=TestClient(app,base_url='http://127.0.0.1' if app is self.local else 'https://cloud.example')
        self.addCleanup(client.close)
        token=client.post('/api/auth/login',json=dict(username=name,password=pw)).json()['csrf_token']
        client.headers['X-CSRF-Token']=token
        return client

    def forward(self,path,key,payload):
        if path==ACCEPT:
            self.sent.append((key,payload))
        response=self.transport.post(path,json=payload,headers={'X-ECG-Archive':key})
        if response.status_code!=200:
            raise HTTPException(response.status_code,response.json()['detail'])
        return response.json()

    def link(self,history=False):
        code=self.b.post(self.path+'/code').json()['code']
        preview=self.a.post(self.path+'/preview',json=dict(code=code)).json()
        self.assertEqual(preview['name'],'recipient')
        self.assertEqual(self.a.post(self.path+'/preview',json=dict(code=code)).status_code,403)
        self.assertNotIn('permission',preview)
        self.assertEqual(self.a.post(self.path+'/confirm',json=dict(ticket=preview['ticket'],history=history)).status_code,200)

    def measure(self):
        mid=self.a.post('/api/measurements',json=dict(device_id=self.device,duration_s=60,
                    request_key=uuid4().hex,simulation='flat')).json()['id']
        self.local.state.simulator.step()
        with closing(sqlite3.connect(self.root/'local/cloud.sqlite')) as db,db:
            db.execute('UPDATE measurement_control SET started=started-7 WHERE mid=?',(mid,))
        self.a.post('/api/measurements/'+mid+'/stop')
        self.local.state.simulator.step()
        return self.a.get('/api/studio/live/'+mid).json()['session_id']

    def test_ack_loss_retry_no_duplicate_and_no_raw_transfer(self):
        self.link()
        sid=self.measure()
        self.a.post('/api/studio/save/'+uuid4().hex+'/sim/60/600')
        def lost(*args):
            self.forward(*args)
            raise OSError('lost response')
        self.worker.remote=lost
        self.worker.step()
        self.assertEqual(self.a.get(self.path).json()['pending'],1)
        self.worker.remote=self.forward
        self.a.post(self.path+'/retry')
        self.worker.step()
        self.worker.step()
        self.assertEqual(self.b.get('/api/sessions').json()['total'],1)
        self.assertEqual(len(self.sent),2)
        key,payload=self.sent[-1]
        self.assertEqual(set(payload),{'kind','ticks','planned','fingerprint','started','sid'})
        self.assertEqual(self.a.get(self.path).json()['pending'],0)
        self.assertEqual(self.a.get(self.path).json()['sent'],1)
        path='/api/studio/record/'+sid
        self.assertEqual(self.a.get(path).json()['raw'],self.b.get(path).json()['raw'])
        self.assertEqual(self.login(self.cloud,'other').get(path).status_code,404)
        for invalid in (dict(payload,kind='real'),dict(payload,ticks=700),dict(payload,owner='other')):
            res=self.transport.post(ACCEPT,headers={'X-ECG-Archive':key},json=invalid)
            self.assertEqual(res.status_code,422)
        self.assertEqual(self.transport.get('/api/sessions',headers={'X-ECG-Archive':key}).status_code,401)
        self.b.post(self.path+'/revoke')
        self.assertEqual(self.transport.post(ACCEPT,headers={'X-ECG-Archive':key},json=payload).status_code,403)

    def test_explicit_history_trash_and_session_expiry(self):
        sid=self.measure()
        self.link()
        self.worker.step()
        self.assertFalse(self.sent)
        self.link(history=True)
        self.a.post('/api/sessions/'+sid+'/trash')
        self.worker.step()
        self.assertFalse(self.sent)
        self.assertEqual(self.a.post('/api/sessions/'+sid+'/restore').status_code,200)
        self.assertEqual(self.a.get(self.path).json()['pending'],1)
        self.b.post('/api/auth/logout')
        self.worker.step()
        self.assertFalse(self.a.get(self.path).json()['linked'])
        self.assertEqual(self.a.get(self.path).json()['pending'],1)

    def test_conflict_does_not_block_newer_record(self):
        self.link()
        first=self.measure()
        second=self.measure()
        def conflict(path,key,payload):
            if payload['sid']==first:
                raise HTTPException(409,'conflict')
            return self.forward(path,key,payload)
        self.worker.remote=conflict
        self.worker.step()
        self.worker.step()
        status=self.a.get(self.path).json()
        self.assertEqual((status['pending'],status['blocked'],status['sent']),(1,1,1))
        self.assertEqual(self.b.get('/api/studio/record/'+second).status_code,200)
        self.worker.remote=self.forward
        self.a.post(self.path+'/retry')
        self.worker.step()
        self.assertEqual(self.a.get(self.path).json()['sent'],2)

    def test_no_cross_account_link_or_unauthenticated_access(self):
        code=self.b.post(self.path+'/code').json()['code']
        preview=self.a.post(self.path+'/preview',json=dict(code=code)).json()
        other=self.login(self.local,'second')
        self.assertEqual(other.post(self.path+'/confirm',json=preview).status_code,422)
        self.assertEqual(other.post(self.path+'/confirm',json={'ticket':preview['ticket']}).status_code,409)
        self.assertEqual(self.b.post(ACCEPT,json={}).status_code,403)
        self.assertEqual(self.transport.post(REDEEM).status_code,403)
        self.assertEqual(self.b.post(self.path+'/code',headers={'X-CSRF-Token':''}).status_code,403)
        self.assertEqual(self.a.get(self.path).json(),dict(cloud=False,linked=False))
