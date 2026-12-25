"""Local replay must obey the normal platform's access and storage rules."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from course.__main__ import workbench
from course.platform import add_studio
from server import create_app


class PlatformStudioTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.app = workbench(self.root)
        self.client = TestClient(self.app, base_url='http://127.0.0.1')
        self.addCleanup(self.client.close)
        self.headers = {'X-ECG-Register': 'local'}

    def test_studio_template_matches_installed_client(self):
        self.register()
        legacy=self.client.get('/api/studio/view').json()['html']
        current=self.client.get('/api/studio/view?layout=2').json()['html']
        self.assertIn('<details id="insights" hidden>', legacy)
        self.assertNotIn('id="ai-confirm"', legacy)
        for key in ('ask-ai','insights','snippet','overview','review-mode'):
            for html in (legacy,current):
                self.assertEqual(html.count(f'id="{key}"'),1)
        for key in ('mark-next','ai-confirm','advice-panel','beat-spacing'):
            self.assertIn(f'id="{key}"', current)

    def register(self, name='student'):
        c = self.client
        values = dict(username=name, password=uuid4().hex)
        response = c.post('/api/auth/register', json=values, headers=self.headers)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertFalse(response.json()['is_admin'])
        token = c.post('/api/auth/login', json=values).json()['csrf_token']
        c.headers['X-CSRF-Token'] = token
        return values

    def test_journal_draft_is_private_by_account_and_channel(self):
        from course import ai_setup
        self.register()
        url='/api/studio/journal-draft/desktop/2026-12-22'
        payload={'draft':{'base':'[]','text':'["sensitive note"]'}}
        c=self.client
        with patch.object(ai_setup,'protect',side_effect=lambda data, decrypt=False:data[::-1]):
            self.assertEqual(c.post(url,json=payload).status_code,200)
            self.assertEqual(c.get(url).json(),payload)
            self.assertEqual(c.get(url.replace('desktop','linked')).json(),{'draft':None})
            self.assertEqual(c.post(url.replace('2026-12-22','invalid'),json=payload).status_code,422)
            self.assertEqual(c.post(url,json={'draft':{'text':'x'}}).status_code,422)
            for p in self.root.rglob('*.draft'):
                self.assertNotIn(b'sensitive note',p.read_bytes())
            c.headers['X-CSRF-Token']='wrong'
            self.assertEqual(c.post(url,json={'draft':None}).status_code,403)
            c.cookies.clear()
            self.assertIn(c.get(url).status_code,(401,403))
            self.register('another')
            self.assertIsNone(c.get(url).json()['draft'])
            self.assertEqual(c.post(url,json=payload).status_code,200)
            self.assertEqual(c.post(url,json={'draft':None}).status_code,200)
            self.assertIsNone(c.get(url).json()['draft'])

    def test_desktop_progress_survives_restart_and_rejects_stale_or_foreign_writers(self):
        from course import ai_setup
        creds=self.register()
        client=self.client
        uid=client.get('/api/auth/me').json()['user']['id']
        path='/api/studio/desktop-receipts/'+'a'*64
        empty={'version':None,'receipts':{}}
        self.assertEqual(client.get(path).json(),empty)
        data={'journal:2026-11-25':{'revision':None,'attempt':{
            'hash':'h1','item':{'type':'journal','day':'2026-11-25','entry':{'note':'private-note'}}}}}
        payload={'owner':uid,'version':None,'receipts':data}
        with patch.object(ai_setup,'protect',side_effect=lambda value,decrypt=False:value[::-1]):
            self.assertEqual(client.post(path,json=dict(payload,owner='other')).status_code,403)
            saved=client.post(path,json=payload)
            self.assertEqual(saved.status_code,200,saved.text)
            version=saved.json()['version']
            self.assertTrue(version)
            self.assertEqual(client.post(path,json=payload).status_code,409)
            self.assertEqual(client.get(path[:-1]+'b').json(),empty)
            with TestClient(workbench(self.root),base_url='http://127.0.0.1:52222') as new:
                token=new.post('/api/auth/login',json=creds).json()['csrf_token']
                self.assertEqual(new.get(path).json(),{'version':version,'receipts':data})
                self.assertEqual(new.post(path,json=payload).status_code,403)
                new.headers['X-CSRF-Token']=token
                updated=new.post(path,json=dict(payload,version=version,receipts={}))
                self.assertEqual(updated.status_code,200)
                self.assertEqual(client.get(path).json()['receipts'],{})
            client.cookies.clear()
            self.register('other')
            self.assertEqual(client.get(path).json(),empty)

    def test_desktop_progress_cannot_fall_back_to_plaintext(self):
        from course import ai_setup
        self.register()
        uid=self.client.get('/api/auth/me').json()['user']['id']
        path='/api/studio/desktop-receipts/'+'b'*64
        with patch.object(ai_setup,'protect',side_effect=OSError('disk full')):
            r=self.client.post(path,json={'owner':uid,'version':None,'receipts':{}})
        self.assertEqual(r.status_code,503)
        self.assertIsNone(self.client.get(path).json()['version'])

    def test_compact_replay_defers_intermediate_filters(self):
        self.register()
        path='/api/studio/case/sim/600'
        light=self.client.get(path+'?compact=true').json()
        full=self.client.get(path).json()
        self.assertNotIn('hp',light)
        self.assertNotIn('notch',light)
        for field in ('filtered','raw','peaks','quality','stats'):
            self.assertEqual(light[field],full[field])
        self.assertEqual(len(full['hp']),21600)

    def test_simulation_cannot_be_sent_even_with_old_consent(self):
        self.register()
        c = self.client
        sid = c.post(f'/api/studio/save/{uuid4()}/sim/600/3000').json()['session_id']
        path = '/api/studio/record/'+sid
        with patch('course.insights.configuration', return_value=('https://example.test/chat/completions', 'mock', 'token')), \
                patch('course.insights.recommend', return_value='睡前留一点时间放松。若出现心慌，记下持续时间。') as call:
            insight = c.get(path).json()['insight']
            self.assertIsNone(insight['provider'])
            self.assertNotIn('target',insight)
            payload = dict(consent=True, target='old-token', scope='patient-v3')
            def send(**changes):
                return c.post(path+'/coaching', json=dict(payload, **changes))
            self.assertEqual(c.post(path+'/coaching', json=dict(consent=True, target='old-token')).status_code, 403)
            for invalid in [dict(scope='screening-v1'),dict(scope='report-v2'), dict(consent=1), dict(consent=False), dict(extra='data'), dict(target=None)]:
                self.assertEqual(send(**invalid).status_code, 403)
            self.assertEqual(send(target='stale').status_code,403)
            call.assert_not_called()
            self.assertEqual(send().status_code,403)
            self.assertEqual(send(source='实采').status_code,403)
            call.assert_not_called()
            self.assertEqual(c.post('/api/sessions/'+sid+'/trash').status_code, 200)
            self.assertEqual(send().status_code, 409)
            self.register('another')
            self.assertEqual(send().status_code, 404)
            call.assert_not_called()

    def test_public_coaching_recomputes_and_rejects_other_sources(self):
        self.register()
        c = self.client
        path = '/api/studio/summary/mitdb_105/3000'
        result = dict(ticks=3000, quality=.98, counts=dict(N=385,S=2,V=14),
                      stats=dict(intervals=412,mean_rate_bpm=83.5,successive_pairs=411,prr50_percent=9.25),
                      public_source=dict(database='MITDB',record='105',offset=0))
        with patch('course.platform.inputs',return_value=()), patch('course.platform.process'), \
                patch('course.platform.report',return_value=result), \
                patch('course.insights.configuration',return_value=('https://example.test/chat/completions','mock','key')), \
                patch('course.insights.recommend',return_value='测试') as call:
            insight = c.get(path).json()['insight']
            payload = dict(consent=True,scope=insight['scope'],target=insight['target'])
            for kind in ('sim','real','private'):
                self.assertEqual(c.post(path.replace('mitdb_105',kind)+'/coaching',json=payload).status_code,403)
            self.assertEqual(c.post(path+'/coaching',json=dict(payload,metrics={})).status_code,403)
            self.assertEqual(c.post(path+'/coaching',json=dict(payload,consent=False)).status_code,403)
            self.assertIn('本地', c.post(path+'/coaching',json=dict(payload,target='stale')).json()['mode'])
            call.assert_not_called()
            self.assertEqual(c.post(path+'/coaching',json=payload).json()['mode'],'AI 辅助解读')
            call.assert_called_once()
            self.assertEqual(call.call_args.args[1],insight['metrics'])

    def test_same_task_on_two_clients_and_single_early_record(self):
        first = self.client
        credentials = self.register()
        self.assertEqual(first.get('/api/devices').json()['devices'],[])
        other = TestClient(self.app, base_url='http://127.0.0.1')
        self.addCleanup(other.close)
        other.headers['X-CSRF-Token'] = other.post('/api/auth/login',json=credentials).json()['csrf_token']
        code = first.post('/api/studio/bind/new').json()['code']
        self.assertEqual(other.get('/api/device').json()['device_id'],code)
        self.assertTrue(other.get('/api/device').json()['simulated'])
        url = '/api/measurements'
        payload = dict(device_id=code, duration_s=180, simulation='flat', request_key=uuid4().hex)
        mid = other.post(url,json=payload).json()['id']
        self.assertEqual(first.post(url,json=payload).json()['id'],mid)
        self.assertEqual(first.post(url,json=dict(payload,simulation='sim')).status_code,409)
        self.assertEqual(first.post(url,json=dict(payload,request_key=uuid4().hex)).status_code,409)
        self.assertEqual(first.post('/api/studio/bind/'+code).status_code,409)
        self.app.state.simulator.step()
        watch = '/api/studio/live/'+mid
        self.assertEqual(first.get(watch).json()['status'],'recording')
        stop = url+'/'+mid+'/stop'
        for client in (first,other):
            self.assertEqual(client.post(stop).status_code,200)
        self.app.state.simulator.step()
        self.app.state.simulator.step()
        task = first.get(watch).json()
        self.assertEqual(task['status'],'completed',task)
        self.assertLess(task['ticks'],1800)
        self.assertEqual(other.get(watch).json(),task)
        self.assertEqual(first.get('/api/sessions').json()['total'],1)
        report = '/api/studio/record/'+task['session_id']
        self.assertEqual(other.get(report).json()['ticks'],task['ticks'])
        self.register('outsider')
        for path in (watch,report):
            self.assertEqual(first.get(path).status_code,404)
        self.assertEqual(first.post(stop).status_code,404)

    def test_restart_preserves_checkpoint_and_excludes_trash_from_comparison(self):
        from contextlib import closing
        import sqlite3
        self.register()
        c=self.client
        simulator=self.app.state.simulator
        code=c.post('/api/studio/bind/new').json()['code']
        def start():
            return c.post('/api/measurements',json=dict(device_id=code,duration_s=60,
                          simulation='sim',request_key=uuid4().hex)).json()['id']
        def interrupt(age):
            mid=start()
            simulator.step()
            with closing(sqlite3.connect(self.root/'cloud.sqlite')) as db,db:
                db.execute('UPDATE measurement_control SET started=started-? WHERE mid=?',(age,mid))
                db.execute('UPDATE measurement_requests SET updated_at=updated_at-? WHERE id=?',(age-8,mid))
            simulator.recover()
            simulator.recover()
            simulator.step()
            task=c.get('/api/studio/live/'+mid).json()
            self.assertEqual(task['status'],'completed',task)
            self.assertEqual(task['ticks'],80)
            return task['session_id']
        path='/api/studio/record/'
        first=interrupt(150)
        second=interrupt(90)
        report=c.get(path+second).json()
        self.assertTrue(report['interrupted'])
        self.assertEqual(report['previous']['seconds'],8)
        c.post('/api/sessions/'+first+'/trash')
        self.assertIsNone(c.get(path+second).json()['previous'])
        pending=start()
        simulator.recover()
        simulator.step()
        self.assertEqual(c.get('/api/studio/live/'+pending).json()['status'],'failed')

    def test_automatic_save_and_cancel_before_capture(self):
        import sqlite3
        from contextlib import closing
        self.register()
        c = self.client
        code = c.post('/api/studio/bind/new').json()['code']
        url = '/api/measurements'
        def start(seconds):
            return c.post(url,json=dict(device_id=code,duration_s=seconds,request_key=uuid4().hex))
        self.assertEqual(start(90).status_code,422)
        mid = start(60).json()['id']
        self.assertEqual(c.post(url+'/'+mid+'/stop').json()['status'],'failed')
        mid = start(300).json()['id']
        self.app.state.simulator.step()
        with closing(sqlite3.connect(self.root/'cloud.sqlite')) as db, db:
            db.execute('UPDATE measurement_control SET started=started-301 WHERE mid=?',(mid,))
        workbench(self.root).state.simulator.step()
        task = c.get('/api/studio/live/'+mid).json()
        self.assertEqual(task['status'],'completed',task)
        self.assertEqual(task['ticks'],3000)
        self.assertEqual(c.get('/api/sessions').json()['total'],1)

    def test_local_only(self):
        with self.assertRaises(ValueError):
            create_app(self.root, auth_enabled=False, studio=add_studio)
        regular = create_app(self.root, auth_enabled=True, cookie_secure=False)
        self.assertNotIn('/api/auth/register', regular.openapi()['paths'])
        self.assertNotIn('/api/studio/options', regular.openapi()['paths'])
        self.assertEqual(self.client.get('/api/studio/options').status_code, 401)
        self.assertEqual(self.client.get('/', headers={'Host': 'example.com'}).status_code, 400)
        creds = dict(username='tester', password=uuid4().hex)
        self.assertEqual(self.client.post('/api/auth/register', json=creds).status_code, 403)
        self.assertEqual(self.client.post('/api/auth/register', json=dict(creds, is_admin=True),
                                          headers=self.headers).status_code, 422)

    def test_saved_prefix_roundtrip(self):
        self.register()
        c = self.client
        path = f'/api/studio/save/{uuid4()}/flat/270/600'
        self.assertEqual(c.post(path, headers={'X-CSRF-Token': ''}).status_code, 403)
        result = c.post(path).json()
        sid = result['session_id']
        native = '/api/sessions/' + sid
        studio = '/api/studio/record/' + sid
        self.assertEqual(c.post(path).json()['session_id'], sid)
        self.assertEqual(c.post(path.replace('/270/', '/271/')).status_code, 409)
        self.assertEqual(c.get('/api/sessions').json()['total'], 1)
        wave = c.get(native + '/waveform?seconds=60').json()
        self.assertEqual(len(wave['points']), 270 * 36)
        self.assertEqual(wave['session']['source'], 'demo')
        self.assertEqual(len(c.get(native + '/export').text.splitlines()), 270 * 36 + 1)
        with patch('course.platform.inputs', side_effect=AssertionError('must read saved chunks')):
            detail = c.get(studio).json()
            self.assertEqual(detail['ticks'], 270)
            self.assertEqual(detail['planned'], 600)
            self.assertLess(detail['quality'], .9)
            self.assertEqual(detail['peaks'], result['peaks'])
            self.assertEqual(detail['matched'], 0)
            self.assertEqual(c.get(studio + '/window/0').status_code, 404)
        for period in ('day', 'month', 'year'):
            trend = c.get(f'/api/records/trends?period={period}&anchor={date.today()}')
            self.assertEqual(trend.json()['total_records'], 0)
        self.assertEqual(c.post(native + '/trash').status_code, 200)
        self.assertEqual(c.get(studio).status_code, 409)
        self.assertEqual(c.post(path).status_code, 409)
        self.assertEqual(c.post(native + '/restore').status_code, 200)
        self.assertEqual(c.get(studio).status_code, 200)
        chunk = next((self.root / 'sessions' / sid / 'chunks').glob('*.bin'))
        chunk.write_bytes(b'broken')
        self.assertEqual(c.get(studio).status_code, 409)

    def test_isolation(self):
        c = self.client
        self.register()
        with patch('course.platform.source_path', return_value=True):
            self.assertTrue(c.get('/api/studio/options').json()['real'])
        path = f'/api/studio/save/{uuid4()}/sim/1/3000'
        sid = c.post(path).json()['session_id']
        self.assertEqual(c.get('/api/studio/record/' + sid).status_code, 200)
        self.register('second')
        self.assertEqual(c.get('/api/sessions').json()['total'], 0)
        self.assertFalse(c.get('/api/studio/options').json()['real'])
        self.assertEqual(c.get('/api/studio/case/real/1').status_code, 404)
        self.assertEqual(c.get('/api/studio/record/' + sid).status_code, 404)
        self.assertEqual(c.get('/api/sessions/' + sid + '/export').status_code, 404)
        self.assertEqual(c.post(path).status_code, 409)

    def test_bounds_and_failed_save(self):
        self.register()
        c = self.client
        uid = uuid4()
        for invalid in ('sim/0/600', 'sim/601/600', 'real/5/3000', 'flat/10/10'):
            self.assertEqual(c.post(f'/api/studio/save/{uid}/' + invalid).status_code, 422)
        chunks = self.root / 'sessions' / ('play_' + uid.hex) / 'chunks'
        chunks.mkdir(parents=True)
        existing = chunks / '00000001.bin'
        existing.write_bytes(b'preserve')
        path = f'/api/studio/save/{uid}/sim/101/600'
        with self.assertRaises(FileExistsError):
            c.post(path)
        self.assertEqual(c.get('/api/sessions').json()['total'], 0)
        self.assertFalse((chunks / '00000000.bin').exists())
        self.assertEqual(existing.read_bytes(), b'preserve')
        existing.unlink()
        self.assertEqual(c.post(path).status_code, 200)

    def test_device_and_history(self):
        self.register()
        c = self.client
        def post(path):
            return c.post('/api/studio/'+path)
        code = post('bind/new').json()['code']
        self.assertEqual(post('bind/new').status_code, 409)
        self.assertEqual(post('device/'+code+'/claim').json()['added'], 10)
        self.assertEqual(post('device/'+code+'/claim').json()['added'], 0)
        sessions = c.get('/api/sessions').json()['sessions']
        self.assertEqual(len(sessions), 10)
        latest = sessions[0]
        query = '?period=day&utc_offset_minutes=0&anchor='+latest['started_utc'][:10]
        demo = c.get('/api/studio/trends'+query).json()
        self.assertGreater(demo['total_records'], 0)
        self.assertTrue(any(r['hr_mean'] for r in demo['buckets']))
        self.assertEqual(c.get('/api/records/trends'+query).json()['total_records'], 0)
        new = post('bind/'+code).json()['code']
        self.assertNotEqual(new, code)
        self.assertEqual(post('device/'+code+'/claim').status_code, 409)
        self.assertEqual(post(f'save/{uuid4()}/sim/10/600?device={code}').status_code, 409)
        self.assertEqual(post('device/'+new+'/skip').status_code, 200)
        self.assertEqual(post('device/'+new+'/claim').json()['added'], 0)
        self.assertEqual(post('device/'+new+'/unlink').status_code, 200)
        self.assertEqual(c.get('/api/sessions').json()['total'], 10)
        self.register('second')
        self.assertEqual(post('bind/'+new).status_code, 409)
        self.assertEqual(c.get('/api/studio/personal').json()['count'], 0)
        self.assertEqual(c.get('/api/studio/trends'+query).json()['total_records'], 0)

    def test_recycle_only_own_simulation(self):
        self.register()
        c = self.client
        code = c.post('/api/studio/bind/new').json()['code']
        path = f'/api/studio/save/{uuid4()}/sim/123/600?device={code}'
        sid = c.post(path).json()['session_id']
        base = '/api/studio/erase/'+sid
        action = base+'?confirm='+sid
        self.assertEqual(c.post(action).status_code,404)
        c.post('/api/sessions/'+sid+'/trash')
        self.assertEqual(c.post(base+'?confirm=wrong').status_code,422)
        self.assertEqual(c.get('/api/studio/personal').json()['trash'][0]['sid'],sid)
        self.assertEqual(c.post(action).status_code,200)
        self.assertFalse(list((self.root/'sessions'/sid/'chunks').glob('*.bin')))
        self.assertEqual(c.post(path).status_code,409)
        self.assertEqual(c.get('/api/studio/personal').json()['total'],0)

    def test_opt_in_registration(self):
        import sqlite3
        from contextlib import closing
        with patch.dict('os.environ', ECG_SELF_REGISTER='1'):
            regular = create_app(self.root, auth_enabled=True, cookie_secure=False)
        with TestClient(regular) as client:
            def signup(name):
                return client.post('/api/auth/register', json=dict(username=name,password=uuid4().hex),
                                   headers={'X-ECG-Register':'signup'})
            self.assertEqual(signup('blocked').status_code,422)
            with closing(sqlite3.connect(self.root/'cloud.sqlite')) as db, db:
                db.execute('UPDATE devices SET legacy_shared=0')
            response=signup('personal')
            self.assertEqual(response.status_code,201,response.text)
            self.assertFalse(response.json()['is_admin'])
            for i in range(3):
                self.assertEqual(signup('personal').status_code,422)
            self.assertEqual(signup('more').status_code,429)
