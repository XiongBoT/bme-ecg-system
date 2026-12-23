const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const {webcrypto}=require('node:crypto');
const {EventEmitter,once}=require('node:events');
const source=fs.readFileSync(path.join(__dirname,'../web/unified.js'),'utf8');
const channel='ecg-desktop-v1';
const ready={type:'ready',dest:'cloud',name:'alice',profile:'life-cloud'};

// A fresh browser origin per launch, sharing only the local workbench API.
function launch(server,{receiving=false,consent=true}={}){
  const sent=[],browser=new Map(),prompts=[],imports=[],events=new EventEmitter();
  let listener,tick,now=1000;
  const peer={postMessage(data){sent.push(structuredClone(data));events.emit('message')}};
  const state={user:{id:receiving?'cloud':'pc',username:'alice'},ready:true,epoch:1};
  const profile='life-'+state.user.id;
  const view={profile:()=>profile,exportLocal:async()=>({profile,items:structuredClone(server.items)}),
    async importLocal(value){imports.push(value);return {revision:'r1'}}};
  const origin=receiving?'http://127.0.0.1:8700':'https://cloud.example';
  async function api(url,init={}){
    if(url==='/api/studio/desktop-items')return Response.json({owner:'pc',items:[]});
    const data=server.checkpoints.get(url)||{version:null,receipts:{}};
    if(init.method!=='POST')return Response.json(data);
    const payload=JSON.parse(init.body);
    if(server.full||payload.version!==data.version)throw Error('checkpoint unavailable');
    const next={version:webcrypto.randomUUID(),receipts:payload.receipts};
    server.checkpoints.set(url,next);
    return Response.json({version:next.version});
  }
  const label={setAttribute(){}};
  const context={
    state,location:{hostname:'localhost'},TextEncoder,btoa,crypto:webcrypto,Date:{now:()=>now},
    window:{addEventListener(name,fn){if(name==='message')listener=fn},
      removeEventListener(){listener=null}},
    document:{documentElement:{dataset:{}},getElementById:()=>({
      querySelector:selector=>selector==='.topbar'?{after(){}}:null}),
      createElement:tag=>tag==='span'?label:{append(){},remove(){},setAttribute(){}}},
    localStorage:{getItem:k=>browser.get(k),setItem:(k,v)=>browser.set(k,v),removeItem:k=>browser.delete(k)},
    api,confirm:msg=>{prompts.push(msg);return consent},
    setInterval(fn){tick=fn;return 1},clearInterval(){},refresh(){},
  };
  // Exercise the real message handlers, independent of the chart and Vue boot.
  vm.runInNewContext(source.replace('return {active,start,reset,journal,back,latest};',
    'return (peer,origin,mode,v)=>{epoch=state.epoch;view=v;transfer(peer,origin,mode)};'),context);
  context.window.UnifiedHealth(peer,origin,receiving,view);
  const deliver=(data,overrides={})=>listener?.({source:peer,origin,data:{channel,...data},...overrides});
  async function batch(){
    if(!sent.length)await once(events,'message',{signal:AbortSignal.timeout(1200)});
    const msg=sent.shift();
    assert.equal(msg.type,'batch');
    return msg;
  }
  return {sent,browser,prompts,imports,deliver,state,batch,label,tick:()=>tick(),advance:ms=>now+=ms};
}
function workbench(){
  return {checkpoints:new Map(),items:[{type:'journal',day:'2026-11-25',entry:{note:'private note',sleep_minutes:400}}]};
}
test('both windows approve and must keep the same origin, account and profile',async()=>{
  const server=workbench();
  const blocked=launch(server,{receiving:true,consent:false});
  assert.equal(blocked.prompts.length,1);
  assert.deepEqual(blocked.sent.map(x=>x.type),['stop']);
  const cloud=launch(server,{receiving:true});
  assert.equal(cloud.sent[0].type,'ready');
  const pc=launch(server,{consent:false});
  await pc.deliver(ready,{origin:'https://wrong.example'});
  await pc.deliver(ready,{source:{}});
  assert.equal(pc.prompts.length,0);
  await pc.deliver(ready);
  assert.equal(pc.prompts.length,1);
  assert.deepEqual(pc.sent.map(x=>x.type),['stop']);
  const batch={...ready,type:'batch',changes:[{item:server.items[0]}]};
  await cloud.deliver({...batch,dest:'other'});
  await cloud.deliver({...batch,profile:'other'});
  cloud.state.epoch++;
  await cloud.deliver(batch);
  assert.equal(cloud.imports.length,0);
});
// This models 1.1.17's exact revision guard. Earlier windows omit batchId.
function service(){
  let remote=null;
  const writes=[];
  return {writes,edit(value){remote=value},get value(){return remote},
    reply(msg,{lost=false,offline=false}={}){
      const receipts=[],blocked=[];
      for(const {key,hash,item,base} of msg.changes){
        if(offline)break;
        const value=item.entry.sleep_minutes;
        if(remote!==value){
          if(base!==(remote===null?null:'r'+remote)){blocked.push({key,hash});continue}
          writes.push(value);remote=value;
        }
        if(!lost)receipts.push({key,hash,revision:'r'+value});
      }
      return {...ready,type:'done',failed:lost||offline,receipts,blocked};
    }};
}
for(const scenario of ['edit','revert','other device','offline']){
  test('desktop survives a lost acknowledgement and a new launcher port: '+scenario,async()=>{
    const server=workbench(),cloud=service();
    const first=launch(server);
    await first.deliver(ready);
    await first.deliver(cloud.reply(await first.batch()));
    const entry=server.items[0].entry;
    entry.sleep_minutes=410;
    await first.tick();
    await first.deliver(cloud.reply(await first.batch(),{lost:true,offline:scenario==='offline'}));
    entry.sleep_minutes=scenario==='revert'||scenario==='other device'?400:430;
    if(scenario==='other device')cloud.edit(490);
    const pc=launch(server);
    await pc.deliver(ready);
    let msg=await pc.batch();
    if(msg.changes[0].base==='verify-only'){
      await pc.deliver(cloud.reply(msg));
      await pc.tick();
      msg=await pc.batch();
    }
    await pc.deliver(cloud.reply(msg));
    if(scenario==='other device'){
      assert.equal(cloud.value,490);
      assert.match(pc.label.textContent,/冲突/);
    }else{
      assert.equal(cloud.value,entry.sleep_minutes);
      assert.match(pc.label.textContent,/已同步/);
      assert.deepEqual(cloud.writes,scenario==='offline'?[400,430]:[400,410,entry.sleep_minutes]);
    }
    await pc.tick();
    assert.equal(pc.sent.length,0);
    assert.ok(!JSON.stringify([...first.browser,...pc.browser]).includes('private note'));
  });
}
test('unavailable local storage stops the batch before sending',async()=>{
  const server=workbench(),pc=launch(server);
  server.full=true;
  await pc.deliver(ready);
  assert.match(pc.label.textContent,/进度/);
  assert.equal(pc.sent.length,0);
  server.full=false;
  await pc.tick();
  assert.equal((await pc.batch()).changes.length,1);
});
test('an edit during upload is sent before reporting a completed transfer',async()=>{
  const server=workbench(),cloud=service(),pc=launch(server);
  await pc.deliver(ready);
  const before=await pc.batch();
  server.items[0].entry.sleep_minutes=456;
  await pc.deliver(cloud.reply(before));
  assert.doesNotMatch(pc.label.textContent,/已同步/);
  const after=await pc.batch();
  assert.equal(after.changes[0].base,'r400');
  await pc.deliver(cloud.reply(after));
  assert.deepEqual(cloud.writes,[400,456]);
  assert.match(pc.label.textContent,/已同步/);
});
test('only the unfinished part of a batch is retried and another account gets no previous revision',async()=>{
  const server=workbench(),pc=launch(server);
  server.items.push({type:'journal',day:'2026-11-26',entry:{sleep_minutes:450}});
  await pc.deliver(ready);
  const [first,second]=(await pc.batch()).changes;
  await pc.deliver({...ready,type:'done',failed:true,blocked:[],receipts:[
    {key:first.key,hash:first.hash,revision:'r400'}]});
  await pc.tick();
  const remaining=await pc.batch();
  assert.deepEqual(remaining.changes.map(r=>r.key),[second.key]);
  const other=launch(server);
  await other.deliver({...ready,dest:'other',profile:'life-other'});
  const fresh=await other.batch();
  assert.deepEqual(fresh.changes.map(row=>row.base),[null,null]);
});
test('a later completion cannot overwrite a newer checkpoint written from another window',async()=>{
  const server=workbench(),pc=launch(server),cloud=service();
  await pc.deliver(ready);
  const late=cloud.reply(await pc.batch());
  const newer=launch(server);
  server.items[0].entry.sleep_minutes=470;
  await newer.deliver(ready);
  await newer.deliver(cloud.reply(await newer.batch()));
  await newer.deliver(cloud.reply(await newer.batch()));
  await pc.deliver(late);
  await pc.tick();
  assert.equal(pc.sent.length,0);
  assert.deepEqual(cloud.writes,[400,470]);
});
test('missing window response expires and an old acknowledgement cannot clear a newer batch',async()=>{
  const server=workbench(),cloud=service(),pc=launch(server);
  await pc.deliver(ready);
  const old=await pc.batch(),late=cloud.reply(old);
  server.items[0].entry.sleep_minutes=480;
  pc.advance(180000);
  await pc.tick();
  const check=await pc.batch();
  await pc.deliver({...late,batchId:old.batchId});
  await pc.deliver({...cloud.reply(check),batchId:check.batchId});
  await pc.tick();
  const next=await pc.batch();
  await pc.deliver(cloud.reply(next));
  assert.equal(cloud.value,480);
  assert.deepEqual(cloud.writes,[400,480]);
});
test('large transfers carry partial progress across restarts without replaying completed rows',async()=>{
  const server=workbench();
  server.items=Array.from({length:53},(_,i)=>({
    type:'journal',day:new Date(Date.UTC(2026,0,1+i)).toISOString().slice(0,10),
    entry:{sleep_minutes:400+i}
  }));
  const committed=new Set();
  let pc=launch(server);
  await pc.deliver(ready);
  for(let pass=0;pass<12&&committed.size<53;pass++){
    const msg=await pc.batch();
    const receipts=[];
    for(const {key,hash} of msg.changes){
      assert.ok(!committed.has(key),'already acknowledged '+key);
      committed.add(key);
      receipts.push({key,hash,revision:'rev-'+key});
      if(pass%2===0&&receipts.length===7)break;
    }
    const failed=receipts.length<msg.changes.length;
    await pc.deliver({...ready,type:'done',batchId:msg.batchId,failed,receipts,blocked:[]});
    if(failed){
      pc=launch(server);
      await pc.deliver(ready);
    }
  }
  assert.equal(committed.size,53);
  assert.equal(pc.sent.length,0);
  assert.match(pc.label.textContent,/已同步 53/);
});
