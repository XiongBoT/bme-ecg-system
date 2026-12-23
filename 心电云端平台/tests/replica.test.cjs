const {test}=require('node:test');
const assert=require('node:assert/strict');
const R=require('../web/replica.js');
const day='2026-12-20';
const journal=(minutes,note='')=>({type:'journal',day,entry:{activity_minutes:minutes,note}});
const plan={type:'plan',id:'a'.repeat(32),title:'walk',active:true,weekdays:[7],checks:[],history:[{since:day,mask:64}]};
const row=(item,revision='v')=>({item,revision});
async function device(send){
  const {phoneReplica,lifeRequest}=await import('../android/phone-store.mjs');
  const state={journals:{},plans:[],records:[],drafts:{hidden:'private'},posts:['private']};
  const vault={state,change:async fn=>fn(state)};
  const replica=phoneReplica(vault,send,R);
  await replica.enable({owner:'one',profile:'life',username:'tester'});
  return {state,replica,request:lifeRequest(vault,'a','https://phone.invalid')};
}
function fakeCloud(){
  const db=new Map(),requests=[];
  let seq=0;
  async function send(msg){
    requests.push(msg);
    if(!msg.item)return {owner:'one',profile:'life',items:[...db.values()].filter(row=>(row.item.type==='ecg')===(msg.channel==='ecg'))};
    const k=R.key(msg.item),old=db.get(k);
    if(!R.equal(old?.item,msg.item)&&(old?.revision??null)!==msg.base)throw R.failure(409);
    db.set(k,row(msg.item,'v'+(++seq)));
    return db.get(k);
  }
  return {send,db,requests};
}
test('two offline phones converge, restore and resolve conflicts without exposing drafts',async()=>{
  const c=fakeCloud(),a=await device(c.send),b=await device(c.send);
  const path='/api/v1/me/journals/'+day;
  const save=(d,entry)=>d.request(path,{method:'PUT',body:JSON.stringify(entry)});
  await save(a,{activity_minutes:0});
  await a.replica.flush(); await b.replica.flush();
  assert.equal(b.state.journals[day].activity_minutes,0);
  await save(a,{activity_minutes:10});await save(b,{activity_minutes:0,note:'new'});
  await a.replica.flush();await b.replica.flush();await a.replica.flush();
  assert.equal(a.state.journals[day].note,'new');
  assert.equal(b.state.journals[day].activity_minutes,10);
  await save(a,{activity_minutes:21});await save(b,{activity_minutes:22});
  await a.replica.flush();await b.replica.flush();
  assert.equal(b.replica.conflicts().length,1);
  assert.equal(b.state.journals[day].activity_minutes,22);
  await b.replica.resolve('journal:'+day,'cloud');
  await b.replica.flush();
  assert.equal(b.state.journals[day].activity_minutes,21);
  await b.request(path,{method:'DELETE'});
  await b.replica.flush();await a.replica.flush();
  assert.equal(a.state.journals[day],undefined);
  assert.equal(a.state.journalBin[day].activity_minutes,21);
  await a.request(path+'/restore',{method:'POST'});
  await a.replica.flush();await b.replica.flush();
  assert.equal(b.state.journals[day].activity_minutes,21);
  assert.ok(!JSON.stringify(c.requests).includes('private'));
});
test('edits made while posting a merge keep the other phone’s independent fields',async()=>{
  const c=fakeCloud(),path='/api/v1/me/journals/'+day;
  let edit;
  const a=await device(async msg=>{
    const result=await c.send(msg);
    if(msg.item&&edit){const fn=edit;edit=null;await fn()}
    return result;
  });
  const save=n=>a.request(path,{method:'PUT',body:JSON.stringify({activity_minutes:n})});
  await save(1); await a.replica.flush();
  const prior=c.db.get('journal:'+day);
  await c.send(R.write({...prior.item,entry:{...prior.item.entry,note:'other'}},prior.revision));
  await save(2);
  edit=()=>save(3);
  await a.replica.flush();await a.replica.flush();
  const result=c.db.get('journal:'+day).item.entry;
  assert.equal(result.activity_minutes,3);
  assert.equal(result.note,'other');
});

test('one rejected write does not block other uploads and remote cleanup is never mirrored',async()=>{
  const c=fakeCloud();
  const a=await device(async msg=>{
    if(msg.item?.type==='journal')throw R.failure(422);
    return c.send(msg);
  });
  a.state.journals[day]={activity_minutes:1};
  a.state.plans=[plan];
  assert.equal(await a.replica.flush(),422);
  assert.ok(c.db.has(R.key(plan)));
  const item={type:'ecg',id:'d'.repeat(32),kind:'sim',stamp:1,planned:600,ticks:120,
    fingerprint:'abc',interrupted:false,trash:false};
  const key=R.key(item);
  c.db.set(key,row(item));
  await a.replica.flush();
  assert.equal(a.state.records.length,1);
  c.db.delete(key);
  a.state.records[0].trash=true;
  await a.replica.flush();
  assert.equal(a.state.records.length,1);
  assert.ok(!c.db.has(key));
  assert.ok(!a.replica.background().changes.some(x=>x.item.type==='ecg'));
});
test('local cleanup can complete a queued soft delete without re-import or cross-device purge',async()=>{
  const c=fakeCloud(),a=await device(c.send);
  const item={type:'ecg',id:'d'.repeat(32),kind:'sim',stamp:1,planned:600,ticks:120,
    fingerprint:'abc',interrupted:false,trash:false};
  const key=R.key(item);
  c.db.set(key,row(item));
  a.state.removed={[key]:{base:'v'}};
  await a.replica.flush();
  assert.equal(a.state.records.length,0);
  assert.equal(c.db.get(key).item.trash,true);
  c.db.set(key,row(item,'restored'));
  await a.replica.flush();
  assert.equal(a.state.records.length,0);
  assert.equal(c.db.get(key).item.trash,false);
});

test('an offline unlock uses the background acknowledgement before applying a newer pull',async()=>{
  const c=fakeCloud(),a=await device(c.send);
  await a.request('/api/v1/me/journals/'+day,{method:'PUT',body:JSON.stringify({activity_minutes:63})});
  const {changes,...scope}=a.replica.background();
  const confirmed=[await c.send(changes[0])];
  const remote=structuredClone(confirmed[0].item);
  remote.entry.activity_minutes=74;
  const rows=[await c.send(R.write(remote,confirmed[0].revision))];
  const before=c.requests.length;
  await a.replica.flush({...scope,generation:scope.generation+1,rows,confirmed});
  assert.equal(a.state.journals[day].activity_minutes,63);
  await a.replica.flush({...scope,rows,confirmed});
  assert.equal(a.state.journals[day].activity_minutes,74);
  assert.equal(a.replica.pending(),0);
  assert.equal(c.requests.length,before);
});
test('a stale blank form cannot replace a deleted journal',async()=>{
  const c=fakeCloud(),a=await device(c.send);
  const path='/api/v1/me/journals/'+day;
  const body=JSON.stringify({activity_minutes:42});
  await a.request(path,{method:'PUT',body});
  await a.request(path,{method:'DELETE'});
  const stale=await a.request(path,{method:'PUT',body,headers:{'If-Match':'empty'}});
  assert.equal(stale.status,409);
  assert.equal(a.state.journalBin[day].activity_minutes,42);
});

test('a late cloud pull cannot erase a fresh local change or cross a pause',async()=>{
  const c=fakeCloud();
  let hook;
  const a=await device(async msg=>{const result=await c.send(msg);if(hook){const run=hook;hook=null;await run()}return result});
  c.db.set('journal:'+day,row(journal(100)));
  hook=()=>{a.state.journals[day]={activity_minutes:30}};
  await a.replica.flush();
  assert.equal(a.state.journals[day].activity_minutes,30);
  hook=()=>a.replica.pause();
  await a.replica.flush();
  assert.equal(a.state.sync.active,false);
  assert.equal(c.db.get('journal:'+day).item.entry.activity_minutes,100);
});
test('independent edits merge, overlapping edits and deletion versus edit require a choice',()=>{
  const base=journal(0,'one'), a=journal(10,'one'),b=journal(0,'two');
  assert.deepEqual(R.merge(base,a,b),journal(10,'two'));
  assert.equal(R.merge(base,a,journal(20,'one')),null);
  assert.equal(R.merge(base,a,{...base,trash:true}),null);
  assert.deepEqual(R.merge(plan,{...plan,title:'run',checks:[day]},{...plan,checks:['2026-12-27']}),
    {...plan,title:'run',checks:[day,'2026-12-27']});
});
test('copy in both directions, preserve a later local edit after a lost ack, no resurrection on purge',()=>{
  const k='journal:'+day;
  const compare=(a,b,past)=>R.compare(a?[row(a,'a')]:[],b?[row(b,'b')]:[],past?{[k]:past}:{})[0];
  assert.deepEqual(compare(null,journal(5)).value,journal(5));
  assert.equal(compare(journal(2),journal(3)).conflict,true);
  assert.deepEqual(compare(journal(1),journal(2),{base:journal(1),attempt:journal(2)}).value,journal(1));
  assert.equal(compare(journal(2),null,{base:journal(2)}),undefined);
  assert.equal(compare(null,journal(2),{base:journal(2)}),undefined);
  assert.equal(compare(journal(3),journal(3)).conflict,false);
});
test('desktop checkpoints survive a lost response and preserve both sides of a conflict',async()=>{
  const local=fakeCloud(),remote=fakeCloud(),memory={},saved=[],key='journal:'+day;
  const user={owner:'one',profile:'life'};
  let drop=true;
  const push=async cmd=>{
    const reply=await remote.send(cmd);
    if(cmd.item&&drop){drop=false;throw R.failure(503)}
    return reply;
  };
  const round=choice=>R.reconcile(local.send,user,push,user,memory,async()=>saved.push(structuredClone(memory)),choice);
  local.db.set(key,row(journal(1)));
  remote.db.set(R.key(plan),row(plan));
  await assert.rejects(round(),e=>e.status===503);
  assert.equal(saved.at(-1)[key].attempt.entry.activity_minutes,1);
  local.db.set(key,row(journal(2)));
  await round();
  assert.equal(remote.db.get(key).item.entry.activity_minutes,2);
  assert.equal(local.db.get(R.key(plan)).item.title,plan.title);
  local.db.set(key,row(journal(3),'L'));
  remote.db.set(key,row(journal(4),'R'));
  assert.equal((await round()).conflicts.length,1);
  assert.equal(local.db.get(key).item.entry.activity_minutes,3);
  await round({[key]:{local:'L',cloud:'R',side:'cloud'}});
  assert.equal(local.db.get(key).item.entry.activity_minutes,4);
  assert.equal((await round()).changed,0);
});

test('desktop can continue with unrelated records after a per-record conflict',async()=>{
  const a=fakeCloud(),b=fakeCloud(),user={owner:'one',profile:'life'};
  a.db.set('journal:'+day,row(journal(1)));
  a.db.set(R.key(plan),row(plan));
  const send=async msg=>{
    if(msg.item?.type==='journal')throw R.failure(409);
    return b.send(msg);
  };
  const result=await R.reconcile(a.send,user,send,user,{},async()=>{});
  assert.equal(result.blocked,1);
  assert.equal(b.db.get(R.key(plan)).item.title,plan.title);
});

test('legacy plan number maps to the existing record, not a second plan',()=>{
  const prior={...plan,id:'b'.repeat(32)};
  const changes=R.compare([row(prior)],[row(plan)],{},{[prior.id]:plan.id});
  assert.equal(changes.length,1);
  assert.equal(changes[0].leftId,prior.id);
  assert.equal(changes[0].key,'plan:'+plan.id);
  assert.equal(changes[0].conflict,false);
});
test('pagination validates the profile on every page and never accepts an invalid cursor',async()=>{
  const account={owner:'u',profile:'p'};
  let page=0;
  const fetch=async q=>q.channel==='ecg'?{owner:'u',items:[]}:
    {profile:++page===1?'p':'other',items:[],next:'cursor'};
  await assert.rejects(R.snapshot(fetch,account,[]),e=>e.status===403);
  await assert.rejects(R.snapshot(async q=>({owner:'u',profile:'p',next:'one',items:[]}),account,[]));
});
