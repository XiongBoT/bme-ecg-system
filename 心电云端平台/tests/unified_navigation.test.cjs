const test=require('node:test'), assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../web/unified.js'),'utf8');

// Simulate the delay between the dashboard's login and Vue's first route.
function dashboard(){
  let ready,finish;
  const session=new Promise(r=>{ready=r}), firstPage=new Promise(r=>{finish=r});
  const visits=[], shell={dataset:{mobileView:'records'}}, host={hidden:true};
  const env={window:{scrollTo(){}},location:{hostname:'workbench.invalid'},state:{epoch:1,ready:true},
    document:{documentElement:{dataset:{}},getElementById:id=>id==='workspace-shell'?shell:host},
    session, firstPage, visits};
  const init=`
    epoch=1;pending=session;status={};panel={hidden:false};mark=()=>{};
    view={open:async path=>{visits.push(path);await firstPage;current=path}};
    return {open,ready:()=>{pending=null}};
  `;
  const end=source.lastIndexOf('  return {active,start,reset,');
  assert.ok(end>0);
  vm.runInNewContext(source.slice(0,end)+init+'})();',env);
  const api=env.window.UnifiedHealth;
  return {visits,host,open:api.open,ready(){api.ready();ready()},finish};
}
test('repeated discovery presses during sign-in mount one community page',async()=>{
  const d=dashboard(), a=d.open('/community'),b=d.open('/community');
  d.ready();d.finish();await Promise.all([a,b]);
  assert.deepEqual(d.visits,['/community']);
  assert.equal(d.host.hidden,false);
});
test('the last discovery tab waits for the first page to mount',async()=>{
  const d=dashboard();d.ready();
  const a=d.open('/community'), b=d.open('/knowledge'),c=d.open('/challenges');
  assert.deepEqual(d.visits,['/community']);
  d.finish();await Promise.all([a,b,c]);
  assert.deepEqual(d.visits,['/community','/challenges']);
  assert.equal(d.host.hidden,false);
});
