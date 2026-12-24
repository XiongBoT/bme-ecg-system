"""Opt-in cloud workspace uses the existing authenticated platform."""
import os
from pathlib import Path
import sqlite3
import tempfile
from contextlib import closing
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from server import create_app


class PersonalCloudTests(unittest.TestCase):
    def test_ecg_replica_compare_and_restore(self):
        from course.analysis import inputs, process
        app=create_app(self.data)
        c=self.login(app)
        uid=c.get('/api/auth/me').json()['user']['id']
        def sync(**data):
            return c.post('/api/studio/replica',json={'owner':uid,**data})
        item=dict(type='ecg', id=uuid4().hex, kind='sim', ticks=80, planned=600,
                  stamp=1797123456000, fingerprint=process('sim',*inputs('sim'))['fingerprint'])
        self.assertEqual(sync(owner='another').status_code,403)
        saved=sync(item=item)
        self.assertEqual(saved.status_code,200)
        row,=sync().json()['items']
        self.assertEqual(row['item']['id'],item['id'])
        self.assertEqual(sync(item=item).json(),saved.json())
        self.assertEqual(sync(item={**item,'ticks':70},base=row['revision']).status_code,409)
        trash={**item,'trash':True}
        self.assertEqual(sync(item=trash).status_code,409)
        deleted=sync(item=trash,base=row['revision']).json()
        self.assertTrue(sync().json()['items'][0]['item']['trash'])
        self.assertEqual(sync(item=item,base=deleted['revision']).status_code,200)
        sid='play_'+item['id']
        self.assertEqual(c.get('/api/studio/record/'+sid).json()['ticks'],80)
        self.assertTrue(c.post('/api/sessions/'+sid+'/trash').is_success)
        self.assertTrue(sync().json()['items'][0]['item']['trash'])
        self.assertTrue(c.post('/api/studio/erase/'+sid,params={'confirm':sid}).is_success)
        self.assertEqual(sync().json()['items'],[])
        self.assertNotEqual(sync(item=item).status_code,200)

    def test_offline_replay_identity_and_idempotence(self):
        from course.analysis import inputs, process
        app=create_app(self.data)
        c=self.login(app)
        uid=c.get('/api/auth/me').json()['user']['id']
        path='/api/studio/phone'
        item=dict(owner=uid, id=str(uuid4()), kind='sim', ticks=131, planned=600,
                  stamp=1797123456000, fingerprint=process('sim',*inputs('sim'))['fingerprint'])
        def send(**updates):
            return c.post(path,json={**item,**updates})
        self.assertEqual(send(owner='another').status_code,403)
        self.assertEqual(send(kind='afdb').status_code,422)
        self.assertEqual(send(ticks=601).status_code,422)
        self.assertEqual(send(fingerprint='0'*64).status_code,409)
        sid=send().json()['session_id']
        self.assertEqual(send().json()['session_id'],sid)
        self.assertEqual(send(stamp=item['stamp']+1000).status_code,409)
        self.assertEqual(send(ticks=132).status_code,409)
        other=self.login(app)
        self.assertEqual(other.get('/api/sessions').json()['total'],1)
        wave=other.get('/api/sessions/'+sid+'/waveform?seconds=60').json()
        self.assertEqual(len(wave['points']),131*36)
        self.assertEqual(wave['session']['source'],'demo')
        self.assertEqual(other.get('/api/studio/record/'+sid).json()['ticks'],131)
        self.assertEqual(other.get('/api/studio/personal').json()['count'],1)
        self.assertRegex(sid,r'^play_[a-f0-9]{32}$')
        self.assertEqual(other.post('/api/sessions/'+sid+'/trash').status_code,200)
        self.assertEqual(other.get('/api/studio/personal').json()['trash'][0]['sid'],sid)
        self.assertEqual(send().status_code,409)
        self.assertTrue(other.post('/api/studio/erase/'+sid,params={'confirm':sid}).json()['erased'])
        self.assertEqual(send().status_code,409)
        self.assertEqual(c.get('/api/studio/personal').json()['count'],0)

    def test_cloud_workbench_no_implicit_grants_and_session_revocation(self):
        os.environ['ECG_CLOUD_WORKBENCH_LOGIN']='1'
        with self.assertRaises(RuntimeError):
            create_app(self.data)
        key=uuid4().hex
        os.environ.update(ECG_HEARTLIFE_URL='https://cloud.example/heartlife/',
                          ECG_HEARTLIFE_CLIENT_SECRET=key)
        with patch('course.companion.install_assets'):
            app=create_app(self.data)
        c=self.login(app)
        self.assertTrue(c.get('/api/auth/config').json()['unified_cloud'])
        self.assertEqual(c.post('/api/heartlife/open',json={}).status_code,403)
        self.assertFalse(c.get('/api/heartlife/link').json()['linked'])
        ticket=c.post('/api/heartlife/open',json={'login_only':True}).raise_for_status().json()
        path='/api/heartlife/workbench-session'
        self.assertEqual(c.post(path,json=ticket).status_code,401)
        c.headers['X-HeartLife-Key']=key
        profile=c.post(path,json=ticket).raise_for_status().json()
        self.assertTrue(profile['profile_only'])
        self.assertIsNone(profile['code'])
        self.assertEqual(c.post(path,json=ticket).status_code,401)
        c.post('/api/auth/logout').raise_for_status()
        self.assertEqual(c.post(path,json={'lease':profile['lease']}).status_code,401)

    def test_desktop_import_rechecks_account_and_rejects_cross_owner(self):
        app=create_app(self.data)
        c=self.login(app)
        from datetime import datetime, timezone
        payload=dict(owner=c.get('/api/auth/me').json()['user']['id'],id=uuid4().hex,
                     started=datetime.now(timezone.utc).isoformat(),kind='sim',planned=600,ticks=55,
                     fingerprint=app.state.simulator.checked('sim',600)['fingerprint'])
        path='/api/studio/desktop-import'
        first=c.post(path,json=payload)
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(c.post(path,json=payload).json(),first.json())
        self.assertEqual(c.post(path,json=dict(payload,owner='other')).status_code,403)
        self.assertEqual(c.post(path,json=dict(payload,ticks=32)).status_code,409)
        self.assertEqual(c.get('/api/studio/desktop-items').status_code,404)
        self.assertEqual(c.get('/api/studio/desktop-receipts/'+'a'*64).status_code,404)

    def test_cloud_ai_is_opt_in_and_consent_is_single_use(self):
        with patch.dict(os.environ,ECG_AI_CHAT_URL='https://example.test/chat/completions',
                        ECG_AI_MODEL='mock',ECG_AI_KEY='fixture',ECG_CLOUD_AI_ENABLED='0'), \
                patch('course.insights.recommend',return_value='review') as provider:
            c=self.login(create_app(self.data))
            sid=c.post(f'/api/studio/save/{uuid4()}/sim/600/600').raise_for_status().json()['session_id']
            path='/api/studio/record/'+sid
            self.assertIsNone(c.get(path).json()['insight']['provider'])
            os.environ['ECG_CLOUD_AI_ENABLED']='1'
            os.environ['ECG_AI_OWNER_ID']='another-user'
            self.assertIsNone(c.get(path).json()['insight']['provider'])
            os.environ['ECG_AI_OWNER_ID']=c.get('/api/auth/me').json()['user']['id']
            insight=c.get(path).json()['insight']
            self.assertIsNone(insight['provider'])
            self.assertNotIn('target',insight)
            old=dict(consent=True,target='stale',scope='patient-v3')
            self.assertEqual(c.post(path+'/coaching',json=old).status_code,403)
            provider.assert_not_called()
            # Consent still applies to an eligible public report, bound to its source and owner.
            result=dict(ticks=3000,quality=.98,counts=dict(N=385,S=2,V=14),
                        stats=dict(intervals=412,mean_rate_bpm=83.5,successive_pairs=411,prr50_percent=9.25),
                        public_source=dict(database='MITDB',record='105'))
            other=path
            path='/api/studio/summary/mitdb_105/3000'
            with patch('course.platform.inputs',return_value=()), patch('course.platform.process'), \
                    patch('course.platform.report',return_value=result):
                os.environ['ECG_AI_OWNER_ID']='another-user'
                self.assertIsNone(c.get(path).json()['insight']['provider'])
                os.environ['ECG_AI_OWNER_ID']=c.get('/api/auth/me').json()['user']['id']
                insight=c.get(path).json()['insight']
                payload=dict(consent=True,target=insight['target'],scope=insight['scope'])
                self.assertEqual(c.post(other+'/coaching',json=payload).status_code,403)
                self.assertEqual(c.post(path.replace('3000','600')+'/coaching',json=payload).status_code,409)
                provider.assert_not_called()
                self.assertEqual(c.post(path+'/coaching',json=payload).json()['mode'],'AI 辅助解读')
                self.assertEqual(c.post(path+'/coaching',json=payload).status_code,409)
            provider.assert_called_once()

    def test_public_replay_does_not_block_measuring(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from course.platform import PUBLIC
        app=create_app(self.data)
        checked=app.state.simulator.checked
        started,release=Event(),Event()
        def compute(kind,*args):
            if kind in PUBLIC:
                started.set()
                release.wait(8)
            return kind
        with patch('course.platform.inputs',return_value=()), patch('course.platform.process',side_effect=compute), ThreadPoolExecutor(2) as pool:
            slow=pool.submit(checked,next(iter(PUBLIC)),600)
            try:
                self.assertTrue(started.wait(3))
                self.assertEqual(pool.submit(checked,'sim',600).result(timeout=2),'sim')
            finally:
                release.set()
            self.assertIn(slow.result(),PUBLIC)

    def test_cloud_companion_requires_secure_authenticated_session(self):
        from course.companion import install_phone_routes
        app=create_app(self.data)
        install_phone_routes(app, 12345, cloud=True)
        self.assertNotIn('/api/v1/{path}', {r.path for r in app.routes if hasattr(r,'path')})
        with TestClient(app,base_url='https://cloud.example') as c:
            self.assertEqual(c.get('/api/life-ui/me').status_code,401)
            csrf=c.post('/api/auth/login',json=self.creds).json()['csrf_token']
            self.assertEqual(c.get('/api/life-ui/me').status_code,403)
            c.headers['X-CSRF-Token']=csrf
            self.assertEqual(c.post('/api/life-ui/auth/login',json={}).status_code,403)
            self.assertEqual(c.get('/api/v1/me').status_code,404)
            c.base_url='http://cloud.example'
            self.assertIn(c.get('/api/life-ui/me').status_code,(401,403))

    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data=Path(folder.name)
        env=patch.dict(os.environ,ECG_DEPLOYMENT='cloud',ECG_AUTH_REQUIRED='1',
                       ECG_COOKIE_SECURE='1',ECG_PUBLIC_ACCESS='0',ECG_SELF_REGISTER='0',
                       ECG_PERSONAL_WORKSPACE='0')
        env.start()
        self.addCleanup(env.stop)
        self.original=create_app(self.data)
        self.creds=dict(username='existing',password=uuid4().hex)
        self.original.state.auth.create_user('operator',uuid4().hex,True)
        self.original.state.auth.create_user('existing',self.creds['password'],False)
        os.environ.update(ECG_PERSONAL_WORKSPACE='1',ECG_PUBLIC_ACCESS='1')

    def login(self,app):
        c=TestClient(app,base_url='https://cloud.example')
        self.addCleanup(c.close)
        c.headers['X-CSRF-Token']=c.post('/api/auth/login',json=self.creds).json()['csrf_token']
        return c

    def test_existing_account_and_same_record_across_modes(self):
        app=create_app(self.data)
        first,second=self.login(app),self.login(app)
        config=first.get('/api/auth/config').json()
        self.assertTrue(config['personal_workspace'])
        # The cloud WebView loads studio JS from the server, even on a 1.1.21 APK.
        view=first.get('/api/studio/view').json()['html']
        self.assertIn('id="ai-confirm"',view)
        self.assertEqual(view,first.get('/api/studio/view?layout=2').json()['html'])
        old = first.get('/heartlife-connect?companion=authorize',follow_redirects=False)
        self.assertEqual(old.status_code,303)
        self.assertEqual(old.headers['location'],'/')
        self.assertNotIn('studio',config)
        self.assertNotIn('self_register',config)
        self.assertNotIn('/api/auth/register',app.openapi()['paths'])
        self.assertNotIn('/pair',app.openapi()['paths'])
        self.assertEqual(first.get('/studio-assets/studio.js').status_code,200)
        with patch('course.platform.source_path',side_effect=AssertionError('private file access')):
            self.assertFalse(first.get('/api/studio/options').json()['real'])
            self.assertEqual(first.get('/api/studio/case/real/600').status_code,404)
        device=first.post('/api/studio/bind/new').json()['code']
        self.assertTrue(any(d.get('simulated') for d in second.get('/api/devices').json()['devices']))
        mid=second.post('/api/measurements',json=dict(device_id=device,duration_s=60,
                        simulation='sim',request_key=uuid4().hex)).json()['id']
        app.state.simulator.step()
        with closing(sqlite3.connect(self.data/'cloud.sqlite')) as db,db:
            db.execute('UPDATE measurement_control SET started=started-16 WHERE mid=?',(mid,))
        self.assertEqual(first.post('/api/measurements/'+mid+'/stop').status_code,200)
        app.state.simulator.step()
        live=second.get('/api/studio/live/'+mid).json()
        self.assertEqual(live['status'],'completed')
        sid=live['session_id']
        report='/api/studio/record/'+sid
        self.assertEqual(first.get(report).json()['ticks'],live['ticks'])
        self.assertEqual(second.get(report).json()['ticks'],live['ticks'])
        # A server with the extension switched off retains access to the same user data.
        previous=self.login(self.original)
        self.assertEqual(previous.get('/api/sessions').json()['sessions'][0]['session_id'],sid)
        self.assertEqual(previous.get(report).status_code,404)

    def test_workspace_does_not_bypass_registration_or_session_checks(self):
        os.environ.update(ECG_SELF_REGISTER='1')
        app=create_app(self.data)
        c=TestClient(app,base_url='https://cloud.example')
        self.addCleanup(c.close)
        self.assertEqual(c.get('/api/studio/personal').status_code,401)
        self.assertEqual(c.post('/api/auth/register',headers={'X-ECG-Register':'local'},json=self.creds).status_code,403)
        with closing(sqlite3.connect(self.data/'cloud.sqlite')) as db,db:
            db.execute('UPDATE devices SET legacy_shared=0')
        self.assertEqual(c.post('/api/auth/register',headers={'X-ECG-Register':'signup'},
                                json=dict(username='newcomer',password=uuid4().hex)).status_code,201)
        for key,value in [('ECG_COOKIE_SECURE','0'),('ECG_AUTH_REQUIRED','0'),('ECG_DEPLOYMENT','local')]:
            with patch.dict(os.environ,{key:value,'ECG_PUBLIC_ACCESS':'0'}):
                with self.assertRaises(ValueError):
                    create_app(self.data)

    def test_both_extracted_packages_open_without_checkout(self):
        import subprocess
        import sys
        import zipfile
        from deploy import package_cloud
        # Run only from the extracted tree. Loading the optional extension must work
        # even without the original sibling terminal and validation directories.
        check = """
import os, sys, tempfile
from pathlib import Path
from server import create_app
enabled = sys.argv[1]
os.environ.update(ECG_PERSONAL_WORKSPACE=enabled, ECG_PUBLIC_ACCESS='0')
assert Path('course/platform.py').is_file() == (enabled=='1')
assert Path('course/companion.py').is_file() == (enabled=='1')
assert not Path('course/drafts.py').exists()
if enabled=='1':
    from course.companion import install_cloud_workbench
with tempfile.TemporaryDirectory() as data:
    app=create_app(data)
    assert ('/api/studio/options' in app.openapi()['paths']) == (enabled=='1')
    if enabled=='1':
        from course.analysis import benchmarks, inputs, process
        assert benchmarks()['qrsN']>0
        signal,vref=inputs('sim')
        assert len(process('sim',signal[:3600],vref)['frames'])==100
"""
        for enabled in (False,True):
            target=self.data/('personal' if enabled else 'standard')
            with patch.object(package_cloud,'OUTPUT',target):
                archive,_=package_cloud.build(personal=enabled)
            with zipfile.ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                self.assertFalse(any(Path(n).suffix in ('.sqlite','.csv','.key','.pem') for n in z.namelist()))
                z.extractall(target)
            env=os.environ.copy()
            env.pop('PYTHONPATH',None)
            result=subprocess.run([sys.executable,'-B','-X','utf8','-c',check,str(int(enabled))],
                                  cwd=target/'ecg-cloud',env=env,capture_output=True,timeout=120)
            self.assertEqual(result.returncode,0,result.stderr.decode('utf8',errors='replace')[-800:])
