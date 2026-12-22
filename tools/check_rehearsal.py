"""Check two temporary accounts against the loopback rehearsal only."""
import hashlib
from contextlib import contextmanager
import json
from datetime import date, datetime, timezone
from pathlib import Path
import ssl
import sys
import uuid

import httpx


def check(folder):
    root = Path(__file__).resolve().parents[1]
    if folder.parent != root/'work' or not folder.name.startswith('rehearsal-'):
        raise ValueError('Expected the isolated rehearsal directory')
    context = ssl.create_default_context(cafile=str(folder/'session.crt'))
    credentials = json.loads((folder/'trial.json').read_text())
    sys.path.insert(0,str(folder/'ecg-system/ecg-cloud'))
    from course.analysis import inputs

    @contextmanager
    def client(user=None):
        with httpx.Client(base_url='https://127.0.0.1:18443', verify=context, trust_env=False, timeout=90) as c:
            if user:
                auth=c.post('/api/auth/login',json=dict(username=user,password=credentials[user])).raise_for_status().json()
                c.headers['X-CSRF-Token']=auth['csrf_token']
            yield c

    def profile(c):
        ticket=c.post('/api/heartlife/open',json={'login_only':True}).raise_for_status().json()['ticket']
        result=c.post('/api/life-ui/auth/workbench',json={'ticket':ticket}).raise_for_status()
        assert 'secure' in result.headers['set-cookie'].lower()
        c.headers['X-Life-CSRF']=result.json()['csrf_token']

    with client('trialone') as a, client('trialtwo') as b, client() as transfer:
        assert a.get('/health').json()['model_status']=='ready'
        assert a.get('/api/auth/config').json()['unified_cloud']
        assert transfer.get('/api/studio/personal').status_code==401
        options=a.get('/api/studio/options').raise_for_status().json()
        assert not options['real'] and len(options['public_cases'])==24
        profile(a)
        profile(b)
        path='/api/life-ui/me/journals/'+date.today().isoformat()
        note='排练记录 '+uuid.uuid4().hex[:8]
        a.put(path,json=dict(note=note,sleep_minutes=430,activity_minutes=35,mood='good')).raise_for_status()
        assert note in a.get(path).text
        assert b.get(path).status_code==404
        with client('trialone') as other:
            profile(other)
            assert note in other.get(path).text
        print('Private journal persisted across sessions and isolated from the second account.')
        code=a.post('/api/studio/archive/code').raise_for_status().json()['code']
        def redeem():
            return transfer.post('/api/studio-transfer/redeem',headers={'X-ECG-Archive':code})
        grant=redeem().raise_for_status().json()
        assert grant['name']=='trialone' and redeem().status_code==403
        samples,_=inputs('sim')
        fingerprint=hashlib.sha256(samples.astype('<i4').tobytes()).hexdigest()
        sid='play_'+uuid.uuid4().hex
        recipe=dict(sid=sid,kind='sim',ticks=202,planned=600,
                    started=datetime.now(timezone.utc).isoformat(),fingerprint=fingerprint)
        def submit(**changes):
            return transfer.post('/api/studio-transfer/accept',json={**recipe,**changes},
                                 headers={'X-ECG-Archive':grant['permission']})
        for _ in range(2):
            assert submit().raise_for_status().json()['sid']==sid
        assert submit(ticks=199).status_code==409
        assert sum(s['session_id']==sid for s in a.get('/api/sessions').json()['sessions'])==1
        report='/api/studio/record/'+sid
        assert b.get(report).status_code in (403,404)
        assert a.get(report).raise_for_status().json()['ticks']==202
        assert a.post(report+'/coaching',json={'consent':False}).status_code==403
        a.post('/api/studio/archive/revoke').raise_for_status()
        assert submit().status_code==403
        print('Archive code, duplicate, conflict, isolation, consent and revocation OK.')


if __name__=='__main__':
    check(Path(sys.argv[1]).resolve())
