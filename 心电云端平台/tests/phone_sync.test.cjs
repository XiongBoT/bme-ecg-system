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
  return {phoneSync,vault,open};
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
test('offline measurement report identifies the phone, not a hardware terminal',()=>{
  const core=require('../web/experience_core.js');
  const info=core.studioInfo({studio:{kind:'sim',archived:true,phone:true,ticks:2,planned:600}});
  assert.match(info.kind,/手机/);
});
