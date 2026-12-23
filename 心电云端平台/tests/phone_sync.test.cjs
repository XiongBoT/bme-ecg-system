const test=require('node:test'),assert=require('node:assert/strict');
const login={owner:'alice',profile:'life1',username:'A'};
const sample={id:'a',kind:'sim',stamp:123,planned:600,ticks:12,fingerprint:'abc'};
async function fixture(){
  const {phoneSync,unlock}=await import('../android/phone-store.mjs');
  let stored;
  const disk={getItem:()=>stored,setItem:(_,s)=>{stored=s}};
  const open=create=>unlock(disk,'local','safe-local-secret',create);
  const vault=await open(true);
  await vault.change(s=>{
    s.records.push(sample,{...sample,id:'b',trash:true},{...sample,kind:'afdb',id:'c'});
    s.posts.push('private');s.journals['2026-11-25']={sleep_minutes:400,recorded:true};
  });
  return {phoneSync,vault,open,disk};
}
test('explicit consent, durable retries, no cross-account replay or accidental publication',async()=>{
  const {phoneSync,vault,open}=await fixture();
  const calls=[];
  const send=async payload=>{calls.push(payload);return {revision:'v1'}};
  const first=phoneSync(vault,send);
  await first.flush();
  assert.equal(calls.length,0);
  await first.enable(login);
  await phoneSync(vault,async()=>{throw Error('offline')}).flush();
  const restored=await open(false);
  const next=phoneSync(restored,send);
  assert.equal(next.pending(),2);
  await assert.rejects(next.enable({...login,owner:'bob'}));
  await Promise.all([next.flush(),next.flush()]);
  assert.equal(calls.length,2);
  assert.equal(next.pending(),0);
  assert.ok(calls.every(x=>x.owner==='alice'&&x.profile==='life1'));
  assert.ok(!JSON.stringify(calls).includes('private'));
  await restored.change(s=>s.journals['2026-11-25'].sleep_minutes=470);
  await next.flush();
  assert.equal(calls.at(-1).base,'v1');
  await next.pause();
  await restored.change(s=>s.records.push({...sample,id:'new'}));
  await next.flush();
  assert.equal(calls.length,3);
});
test('edits during upload stay pending, conflicts do not block other records',async()=>{
  const {phoneSync,vault}=await fixture();
  const sync=phoneSync(vault,async p=>{
    if(p.item.type==='ecg')throw Object.assign(Error('conflict'),{status:409});
    await vault.change(s=>s.journals['2026-11-25'].sleep_minutes=420);
    return {revision:'v2'};
  });
  await sync.enable(login);
  await sync.flush();
  assert.equal(sync.pending(),2);
  assert.equal(sync.conflicts().length,1);
});
const day='2026-11-25';
for(const type of ['journal','plan']){
  for(const scenario of ['edit','revert','other device','never delivered']){
    test(type+' after lost reply and restart: '+scenario,async()=>{
      const {phoneSync,vault,open}=await fixture();
      const writes=[];
      const edit=value=>vault.change(s=>{
        s.records=[];s.journals={};
        if(type==='journal')s.journals[day]={sleep_minutes:value};
        else s.plans=[{id:'plan-1',title:'walk '+value,checks:value===410?[day]:[]}];
      });
      let remote=null,lose=false;
      const send=async({item,base})=>{
        const value=type==='journal'?item.entry.sleep_minutes:Number(item.title.slice(5));
        if(lose&&scenario==='never delivered')throw Error('offline');
        if(remote!==value){
          if(base!==remote)throw Object.assign(Error('conflict'),{status:409});
          remote=value;
          writes.push(value);
        }
        if(lose)throw Error('lost reply');
        return {revision:remote};
      };
      const sync=phoneSync(vault,send);
      await edit(400);await sync.enable(login);await sync.flush();
      await edit(410);
      lose=true;
      assert.equal(await sync.flush(),503);
      lose=false;
      if(scenario==='other device')remote=490;
      const value=scenario==='revert'||scenario==='other device'?400:430;
      await edit(value);
      const restored=await open(false),retry=phoneSync(restored,send);
      assert.equal(retry.pending(),1);
      await retry.flush();
      if(scenario==='other device'){
        assert.equal(remote,490);
        assert.equal(retry.conflicts().length,1);
      }else{
        assert.equal(remote,value);
        assert.equal(retry.pending(),0);
        assert.deepEqual(writes,scenario==='never delivered'?[400,430]:[400,410,value]);
      }
    });
  }
}
test('a failed durable write never starts a mutable upload or acknowledges it',async()=>{
  const {phoneSync,vault,disk}=await fixture();
  let calls=0;
  const sync=phoneSync(vault,async()=>{calls++;return {revision:'v1'}});
  await vault.change(s=>s.records=[]);
  await sync.enable(login);
  disk.setItem=()=>{throw Error('storage full')};
  assert.equal(await sync.flush(),507);
  assert.equal(calls,0);
  assert.equal(sync.pending(),1);
});
test('recheck a pre-upgrade receipt once, without writing it over a different remote value',async()=>{
  const {phoneSync,vault,open}=await fixture();
  await vault.change(s=>{
    s.records=[];
    s.sync={...login,active:true,receipts:{}};
    for(const date of [day,'2026-11-26']){
      const entry={sleep_minutes:400};
      s.journals[date]=entry;
      s.sync.receipts['journal:'+date]={revision:'old',body:JSON.stringify({type:'journal',day:date,entry})};
    }
  });
  const calls=[];
  const send=async({item,base})=>{
    calls.push(base);
    if(item.day===day)throw Object.assign(Error('conflict'),{status:409});
    return {revision:'same'};
  };
  const first=phoneSync(vault,send);
  assert.equal(first.pending(),2);
  await first.flush();
  const second=phoneSync(await open(false),send);
  await second.flush();
  assert.deepEqual(calls,['verify-only','verify-only']);
  assert.equal(second.conflicts().length,1);
  assert.equal(second.pending(),1);
});
test('a local receipt write failure and an interrupted probe survive pause and restart',async()=>{
  const {phoneSync,vault,disk,open}=await fixture();
  await vault.change(s=>s.records=[]);
  const original=disk.setItem;
  const first=phoneSync(vault,async()=>{
    disk.setItem=()=>{throw Error('disk full')};
    return {revision:'saved'};
  });
  await first.enable(login);
  assert.equal(await first.flush(),507);
  disk.setItem=original;
  await vault.change(s=>s.journals[day].sleep_minutes=450);
  const seen=[];
  const retry=phoneSync(vault,async p=>{
    seen.push(p.base);
    await retry.pause();
    return {revision:'saved'};
  });
  await retry.flush();
  assert.deepEqual(seen,['verify-only']);
  const again=phoneSync(await open(false),async p=>{
    seen.push(p.base);
    return {revision:p.base==='verify-only'?'saved':'final'};
  });
  await again.flush();
  assert.equal(seen.length,1);
  await assert.rejects(again.enable({...login,profile:'other'}));
  await again.enable(login);
  await again.flush();
  assert.deepEqual(seen,['verify-only','verify-only','saved']);
  assert.equal(again.pending(),0);
});
test('offline measurement report identifies the phone, not a hardware terminal',()=>{
  const core=require('../web/experience_core.js');
  const info=core.studioInfo({studio:{kind:'sim',archived:true,phone:true,ticks:2,planned:600}});
  assert.match(info.kind,/手机/);
});
