const {test}=require('node:test');
const assert=require('node:assert/strict');
const file='../android/phone-store.mjs';
test('phone heart rates round to one decimal and preserve missing readings',async()=>{
  const {formatRate}=await import(file);
  assert.equal(formatRate(80.59701492537313),'80.6 次/分');
  assert.equal(formatRate(72.4123),'72.4 次/分');
  assert.equal(formatRate(75),'75.0 次/分');
  for(const value of [null,undefined,NaN,Infinity])assert.equal(formatRate(value),'—');
});
test('phone report never uses future peaks, labels or clinical data',async()=>{
  const {summary}=await import(file);
  const signal={peaks:[{seen:20},{seen:68,rr:800},{seen:99,rr:400}],frames:[[null,null,null,18],[null,null,null,54]],labels:[[30,'S'],[73,'N']]};
  assert.deepEqual(summary(signal,2),{rate:75,seconds:.2,usable:.15,quality:75,count:2,classes:{N:0,S:1,V:0},intervals:1,pairs:0,changes:0});
  assert.equal(summary(signal,1).rate,null);
});
test('phone vault keeps profiles separate and rejects incorrect passwords',async()=>{
  const {unlock}=await import(file);
  const data=new Map(),disk={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)};
  const account=await unlock(disk,'alpha','local-test-1234',true);
  await account.change(state=>{state.journals['2026-12-22']={note:'secret-note'}});
  assert(!JSON.stringify([...data]).includes('secret-note'));
  await assert.rejects(unlock(disk,'alpha','incorrect'));
  await assert.rejects(unlock(disk,'alpha','new password',true));
  assert.equal((await unlock(disk,'alpha','local-test-1234')).state.journals['2026-12-22'].note,'secret-note');
  const next=await unlock(disk,'beta','local-test-1234',true);
  assert.deepEqual(next.state.journals,{});
  disk.setItem=()=>{throw Error('full')};
  await assert.rejects(next.change(s=>s.records.push(1)));
  assert.equal(next.state.records.length,0);
});
test('profile changes wait for durable commit and keep the last state on failure',async()=>{
  const {unlock}=await import(file);
  const data=new Map();
  const disk={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)};
  const profile=await unlock(disk,'offline','test-pass-91',true);
  let fail;
  disk.setItem=()=>new Promise((_,reject)=>{fail=reject});
  const result=profile.change(s=>s.posts.push('draft'));
  const check=assert.rejects(result,/aborted/);
  for(let i=0;!fail&&i<200;i++)await new Promise(resolve=>setTimeout(resolve,5));
  assert.equal(typeof fail,'function');
  fail(Error('aborted'));
  await check;
  assert.deepEqual(profile.state.posts,[]);
  disk.getItem=async k=>data.get(k);
  const reopened=await unlock(disk,'offline','test-pass-91');
  assert.deepEqual(reopened.state.posts,[]);
});
test('phone weekly report counts planned days and preserves missing entries',async()=>{
  const {weekly}=await import(file);
  const week=weekly({journals:{'2026-12-21':{activity_minutes:0}},plans:[{history:[{since:'2026-12-22',mask:127}],checks:['2026-12-22']}],records:[{kind:'sim'}]},'2026-12-21','2026-12-22');
  assert.equal(week.sleep.mean_minutes,null);
  assert.equal(week.activity.total_minutes,0);
  assert.equal(week.plans.due,1);
  assert.equal(week.plans.completed,1);
  assert.equal(week.journal_days,1);
  assert.equal(week.observed_days,2);
});
test('the phone counts Sunday as part of the current week until Monday, just like the server',async()=>{
  const {weekly}=await import(file);
  const monday='2026-12-28',sunday='2027-01-03';
  const state={journals:{
    [monday]:{sleep_minutes:411,mood:'good'},
    '2026-12-30':{sleep_minutes:412,mood:'good'},
    [sunday]:{sleep_minutes:411,activity_minutes:0,mood:'neutral'}
  },plans:[{history:[{since:monday,mask:127}],checks:[monday,sunday]}]};
  const current=weekly(state,monday,sunday);
  assert.equal(current.status,'partial_week');
  assert.equal(current.week_end,sunday);
  assert.equal(current.observed_days,7);
  assert.equal(current.journal_coverage_rate,0.4286);
  assert.deepEqual(current.mood_distribution,{good:2,neutral:1});
  assert.equal(current.daily_series[0].has_journal,true);
  assert.equal(current.daily_series[1].has_journal,false);
  assert.equal(current.sleep.mean_minutes,411.3);
  assert.equal(current.activity.total_minutes,0);
  assert.equal(current.plans.completion_rate,0.2857);
  assert.deepEqual(weekly(state,monday,'2027-01-04'),{...current,status:'completed_week'});
  state.journals['2026-12-29']={sleep_minutes:411};
  assert.equal(weekly(state,monday,sunday).sleep.mean_minutes,411.2);
});
test('offline weekly report defaults to this week and rejects invalid week starts',async()=>{
  const {lifeRequest,dateOf}=await import(file);
  const request=lifeRequest({state:{journals:{},plans:[]}},'tester','https://phone.invalid');
  const path='/api/v1/me/weekly-report';
  const current=await (await request(path)).json();
  assert.ok(current.week_start<=dateOf()&&current.week_end>=dateOf());
  assert.equal(new Date(current.week_start+'T12:00:00').getDay(),1);
  assert.equal(current.status,'partial_week');
  for(const value of ['2024-02-31','2024-02-29','2099-01-05','invalid']){
    const response=await request(path+'?week_start='+value);
    assert.equal(response.status,422,value);
  }
});
test('local adapter serves the original journal and plan contracts without network',async()=>{
  const {lifeRequest,dateOf}=await import(file);
  const vault={state:{plans:[],journals:{},records:[]},change:fn=>fn(vault.state)};
  const request=lifeRequest(vault,'tester','https://phone.invalid');
  const read=async (key,method='GET',payload)=>{
    const response=await request('/api/v1/'+key,{method,body:JSON.stringify(payload)});
    assert.equal(response.status,200,key);
    return response.json();
  };
  await read('auth/workbench','POST',{});
  assert.equal((await read('me')).nickname,'tester');
  const today=dateOf();
  await read('me/journals/'+today,'PUT',{activity_minutes:28});
  assert.equal((await read('me/journals?from='+today+'&to='+today)).items[0].activity_minutes,28);
  const p=await read('me/plans','POST',{title:'日记',weekdays:[1,2,3,4,5,6,7]});
  await read('me/plans/'+p.id+'/checkins/'+today,'PUT');
  assert.equal((await read('me/today')).items[0].completed,true);
  assert.equal((await read('me/plans')).items[0].streak,1);
  assert.equal((await read('me/today')).items[0].streak,1);
  await read('me/plans/'+p.id+'/checkins/'+today,'DELETE');
  assert.equal((await read('me/plans')).items[0].streak,0);
  await assert.rejects(request('https://workbench.invalid/api/v1/me'));
});
test('pause and reschedule preserve today and only replace the next plan version',async()=>{
  const {lifeRequest,dateOf,weekly}=await import(file);
  const vault={state:{plans:[],journals:{}},change:fn=>fn(vault.state)};
  const request=lifeRequest(vault,'tester','https://phone.invalid');
  const plans='/api/v1/me/plans';
  const days=[1,2,3,4,5,6,7],today=dateOf(),next=new Date(today+'T12:00:00');
  next.setDate(next.getDate()+1);
  const tomorrow=dateOf(next);
  const create=await request(plans,{method:'POST',body:JSON.stringify({title:'散步',weekdays:days})});
  const path=plans+'/'+(await create.json()).id;
  assert.ok((await request(path+'/checkins/'+today,{method:'PUT'})).ok);
  const edit=body=>request(path,{method:'PATCH',body:JSON.stringify(body)});
  await edit({active:false});
  assert.equal((await (await request('/api/v1/me/today')).json()).items[0]?.completed,true);
  const plan=vault.state.plans[0];
  assert.deepEqual(plan.history,[{since:today,mask:127},{since:tomorrow,mask:0}]);
  assert.equal(weekly(vault.state,today,tomorrow).plans.due,1);
  await edit({active:true});
  await edit({weekdays:[1,3,5]});
  assert.deepEqual(plan.history,[{since:today,mask:127},{since:tomorrow,mask:21}]);
  assert.deepEqual(plan.checks,[today]);
  assert.equal((await request(path+'/checkins/'+tomorrow,{method:'PUT'})).status,422);
  assert.equal((await request(plans+'/gone',{method:'PATCH',body:'{}'})).status,404);
});
test('offline journals reject unsyncable edits without replacing the saved day',async()=>{
  const {lifeRequest,dateOf}=await import(file);
  const vault={state:{journals:{}},change:fn=>fn(vault.state)};
  const request=lifeRequest(vault,'tester','https://phone.invalid');
  const today=dateOf();
  const put=(day,data)=>request('/api/v1/me/journals/'+day,{method:'PUT',body:JSON.stringify(data)});
  assert.equal((await put(today,{activity_minutes:0})).status,200);
  for(const [day,entry] of [
    ['2099-01-01',{sleep_minutes:420}],['2025-02-29',{activity_minutes:30}],
    [today,{sleep_minutes:null,activity_minutes:null,symptom_tags:[],note:'   '}],
    [today,{activity_minutes:-1}],[today,{sleep_minutes:1441}],[today,{activity_minutes:1.5}],
    [today,{symptom_tags:Array.from({length:11},(_,i)=>String(i))}],
    [today,{note:'a'.repeat(1001)}],[today,{mood:'incorrect'}]
  ]){
    const res=await put(day,entry);
    assert.equal(res.status,422,day);
    assert.ok((await res.json()).error.message);
  }
  assert.deepEqual(Object.keys(vault.state.journals),[today]);
  assert.equal(vault.state.journals[today].activity_minutes,0);
  assert.equal((await put('2024-02-29',{note:'单独记录备注'})).status,200);
  assert.equal((await put(today,{sleep_minutes:1440})).status,200);
});
test('streak skips rest days and unfinished today but stops at missed scheduled days',async()=>{
  const {streak}=await import(file);
  const p={history:[{since:'2026-12-14',mask:31}],checks:['2026-12-17','2026-12-18']};
  assert.equal(streak(p,'2026-12-21'),2);
  assert.equal(streak(p,'2026-12-22'),0);
  p.history.push({since:'2026-12-21',mask:0},{since:'2026-12-22',mask:127});
  p.checks.push('2026-12-22');
  assert.equal(streak(p,'2026-12-22'),3);
});
test('paired transport retries a lost GET once and never repeats writes',async()=>{
  const vm=require('node:vm'),fs=require('node:fs');
  let receive,calls=0;
  const port={postMessage(body){
    const {id,method}=JSON.parse(body);
    calls++;
    this.onmessage({data:JSON.stringify({id,status:method==='GET'&&calls===2?200:0,body:'{}'})});
  }};
  const window={addEventListener:(name,fn)=>{if(name==='message')receive=fn},removeEventListener(){}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../android/link.js'),'utf8'),{
    window,document:{addEventListener(){}},location:new URL('https://workbench.invalid/'),URL,Headers,Response,
    setTimeout:fn=>queueMicrotask(fn)
  });
  receive({data:'ecg-link',ports:[port]});
  assert.equal((await window.fetch('/api/sessions')).status,200);
  assert.equal(calls,2);
  await assert.rejects(window.fetch('/api/measurements',{method:'POST'}));
  assert.equal(calls,3);
  await assert.rejects(window.fetch('/api/sessions'));
  assert.equal(calls,5);
  await assert.rejects(window.fetch('https://example.org/api/sessions'));
  assert.equal(calls,5);
});
