"""The two clients must share a real simulator task, not a fake summary."""
from contextlib import closing
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import test_heartlife_bridge as base
import test_heartlife_measurement as real
from course.__main__ import workbench


class HeartLifeStudio(unittest.TestCase):
    db = base.HeartLifeBridgeTests.db
    exchange = base.HeartLifeBridgeTests.exchange
    bind = real.HeartLifeMeasurementTests.bind
    measure = real.HeartLifeMeasurementTests.measure

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ, ECG_HEARTLIFE_URL='https://health.example/heartlife',
                        ECG_HEARTLIFE_CLIENT_SECRET=base.SECRET):
            self.app = workbench(Path(self.temp.name))
        self.app.state.auth.create_user('alice','abcde')
        self.a = TestClient(self.app,base_url='http://127.0.0.1')
        self.machine = TestClient(self.app,base_url='http://127.0.0.1')
        for client in (self.a,self.machine):
            self.addCleanup(client.close)
        self.a.headers['X-CSRF-Token'] = self.a.post('/api/auth/login',json=dict(username='alice',password='abcde')).json()['csrf_token']
        self.machine.headers['X-HeartLife-Key']=base.SECRET
        self.did=self.a.post('/api/studio/bind/new').json()['code']
        self.day=datetime.now(timezone.utc).date().isoformat()

    def summary(self, **extra):
        params=dict(period='day',anchor=self.day,utc_offset_minutes=0)
        return self.machine.get('/api/heartlife/summary',params={**params,**extra}).json()

    def test_one_task_both_clients_and_daily_summary(self):
        self.bind(True)
        available=self.machine.get('/api/heartlife/devices').json()['devices']
        dev=next(item for item in available if item['device_id']==self.did)
        self.assertTrue(dev['simulated'] and dev['ready'])
        payload=dict(device_id=self.did,simulation='flat')
        first=self.measure(**payload).json()['measurement']
        self.assertEqual(first['simulation'],'flat')
        self.assertEqual(first,self.measure(**payload).json()['measurement'])
        self.assertEqual(self.measure(device_id=self.did,simulation='sim').status_code,409)
        mid=first['id']
        self.app.state.simulator.step()
        with closing(self.db()) as db,db:
            db.execute('UPDATE measurement_control SET started=started-29 WHERE mid=?',(mid,))
        self.assertEqual(self.a.get('/api/studio/live/'+mid).json()['status'],'recording')
        self.assertEqual(self.a.post('/api/measurements/'+mid+'/stop').status_code,200)
        self.app.state.simulator.step()
        result=self.machine.get('/api/heartlife/measurements').json()['measurements'][0]
        self.assertEqual(result['status'],'completed')
        sid=result['session_id']
        report=self.a.get('/api/studio/record/'+sid).json()
        self.assertFalse(self.summary().get('demo_records'))
        summary=self.summary(include_demo=True)
        self.assertEqual(summary['trends']['total_records'],0)
        self.assertFalse(summary['recent_records'])
        self.assertEqual(len(summary['demo_records']),1)
        demo=summary['demo_records'][0]
        self.assertEqual(demo['session_id'],sid)
        self.assertEqual(demo['duration_s'],report['ticks']/10)
        self.assertEqual(demo['quality'],report['quality'])
        self.assertNotIn('raw',demo)
        self.assertFalse(self.summary(anchor='2000-01-01',include_demo=True)['demo_records'])
        for period in ('month', 'year'):
            view = self.summary(period=period, include_demo=True)
            self.assertEqual(view['trends']['total_records'], 0)
            self.assertEqual([r['session_id'] for r in view['demo_records']], [sid])
        day = datetime.fromisoformat(self.day).date()
        week = (day - timedelta(days=day.weekday())).isoformat()
        weekly = self.machine.get('/api/heartlife/weekly-summary', params={
            'week_start': week, 'timezone': 'UTC', 'observed_days': 7})
        self.assertEqual(weekly.json()['total_records'], 0)

    def test_switch_account_trash_restore_and_revoke(self):
        self.bind(True)
        payload = dict(device_id=self.did, simulation='sim')
        mid = self.measure(**payload).json()['measurement']['id']
        self.app.state.simulator.step()
        with closing(self.db()) as db, db:
            db.execute('UPDATE measurement_control SET started=started-12 WHERE mid=?', (mid,))
        self.assertEqual(self.a.post('/api/measurements/'+mid+'/stop').status_code, 200)
        self.app.state.simulator.step()
        sid = self.a.get('/api/studio/live/'+mid).json()['session_id']
        report = '/api/studio/record/'+sid
        record = '/api/sessions/'+sid
        self.assertEqual(self.a.get(report).status_code, 200)

        self.app.state.auth.create_user('bob', 'abcde')
        self.assertEqual(self.a.post('/api/auth/logout').status_code, 200)
        self.assertEqual(self.a.get(report).status_code, 401)

        def sign_in(name):
            reply = self.a.post('/api/auth/login', json=dict(username=name, password='abcde'))
            self.a.headers['X-CSRF-Token'] = reply.json()['csrf_token']

        sign_in('bob')
        self.assertEqual(self.a.get('/api/studio/live/'+mid).status_code, 404)
        self.assertEqual(self.a.get(report).status_code, 404)
        self.assertEqual(self.a.post(record+'/trash').status_code, 404)
        self.assertFalse(self.a.get('/api/heartlife/link').json()['linked'])
        self.a.post('/api/auth/logout')
        sign_in('alice')
        self.assertEqual(self.a.post(record+'/trash').status_code, 200)
        self.assertEqual(self.a.get(report).status_code, 409)
        self.assertFalse(self.summary(include_demo=True)['demo_records'])
        self.assertIsNone(self.machine.get('/api/heartlife/measurements').json()['measurements'][0]['session_id'])
        self.assertEqual(self.a.post(record+'/restore').status_code, 200)
        self.assertEqual(self.summary(include_demo=True)['demo_records'][0]['session_id'], sid)
        self.assertEqual(self.a.delete('/api/heartlife/link').status_code, 200)
        for path in ('measurements', 'devices', 'summary?period=day&anchor='+self.day+'&include_demo=true'):
            self.assertEqual(self.machine.get('/api/heartlife/'+path).status_code, 401)
        self.assertEqual(self.measure(**payload).status_code, 401)
        self.assertEqual(self.a.get(report).status_code, 200)

    def test_readonly_cannot_start_demo(self):
        self.bind()
        self.assertEqual(self.measure(device_id=self.did,simulation='flat').status_code,403)
        self.assertEqual(self.a.get('/api/sessions').json()['total'],0)
