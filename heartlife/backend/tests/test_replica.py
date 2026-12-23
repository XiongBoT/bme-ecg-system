from datetime import datetime, timezone
from uuid import uuid4

from test_epic03_journal import _register_and_login


def test_journal_round_trip_and_trash(client):
    u, csrf = _register_and_login(client)
    client.headers['X-CSRF-Token'] = csrf
    path = '/api/v1/me/replica'
    day = '2026-11-25'
    def request(**data):
        return client.post(path, json={'profile':u['id'], **data})
    assert request(profile='other').status_code == 403
    first = {'type':'journal', 'day':day, 'entry':{'activity_minutes':0, 'note':'private'}}
    initial = request(item=first).json()
    assert initial['revision']
    assert request(item=first).json() == initial
    row, = request().json()['items']
    assert row['revision'] == initial['revision'] and row['item']['entry']['activity_minutes'] == 0
    api = '/api/v1/me/journals/' + day
    guard = {'If-Match': client.get(api).json()['revision']}
    assert client.put(api, json={'note':'unseen'}, headers={'If-Match':'empty'}).status_code == 409
    assert client.put(api,json={'sleep_minutes':420}).is_success
    assert client.put(api, json={'note':'obsolete'}, headers=guard).status_code == 409
    assert client.delete(api, headers=guard).status_code == 409
    assert request(item={**first, 'trash':True},base=row['revision']).status_code == 409
    assert client.delete(api).is_success
    trashed, = request().json()['items']
    assert trashed['item']['trash'] and trashed['item']['entry']['sleep_minutes'] == 420
    assert client.get(api).status_code == 404
    assert request(item=first).status_code == 409
    restore = {**trashed['item'], 'trash':False}
    restored = request(item=restore,base=trashed['revision'])
    assert restored.is_success
    assert request(item=trashed['item'],base=restored.json()['revision']).is_success
    assert client.get('/api/v1/me/journal-bin').json()['days'] == [day]
    assert client.put(api,json={'note':'stale-create'},headers={'If-Match':'empty'}).status_code == 409
    assert client.post(api+'/restore').is_success
    assert client.get(api).json()['sleep_minutes'] == 420
    assert client.get('/api/v1/me/journal-bin').json()['days'] == []
    client.cookies.clear()
    client.headers.pop('X-CSRF-Token')
    other, csrf = _register_and_login(client,account='other_sync')
    client.headers['X-CSRF-Token'] = csrf
    assert request().status_code == 403
    assert request(profile=other['id']).json()['items'] == []


def test_plan_identity_and_concurrent_changes(client):
    u, csrf = _register_and_login(client)
    client.headers['X-CSRF-Token'] = csrf
    api = '/api/v1/me/'
    def call(**payload):
        return client.post(api+'replica',json={'profile':u['id'],**payload})
    day='2026-11-25'
    local_id=str(uuid4())
    original=dict(type='plan',id=local_id,title='walk',history=[dict(since=day,mask=127)],
                  checks=[],active=True,weekdays=list(range(1,8)))
    assert client.post(api+'offline',json={'profile':u['id'],'item':original}).is_success
    snap=call(known=[local_id]).json()
    row,=snap['items']
    remote=row['item']
    assert snap['aliases'][local_id.replace('-','')]==remote['id']
    assert call(item={**remote,'checks':[day]},base=row['revision']).is_success
    assert call(item={**remote,'title':'old'},base=row['revision']).status_code==409
    row,=call().json()['items']
    assert row['item']['checks']==[day]
    cloned={**row['item'],'title':'edited'}
    path=api+'plans/'+remote['id']
    previous=client.get(api+'plans').json()['items'][0]['revision']
    assert call(item=cloned,base=row['revision']).is_success
    assert client.patch(path,json={'title':'lost'},headers={'If-Match':previous}).status_code==409
    current=client.get(api+'plans').json()['items'][0]['revision']
    assert client.patch(path,json={'title':'saved'},headers={'If-Match':current}).is_success
    assert len(client.get(api+'plans').json()['items'])==1
    assert client.get(api+'today').json()['completed_count']==1
    assert call(item={**original,'id':str(uuid4()),'checks':['2026-11-26']}).status_code==422
    assert call(item={**original,'id':str(uuid4())}).is_success
    assert len(call().json()['items'])==2
