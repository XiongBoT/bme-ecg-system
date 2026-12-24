'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../web/unified.js'),'utf8');

// Exercise the actual account lifecycle guards without booting the diary UI.
function page({cloud=true,name='demo',options}={}){
  const state={unifiedCloud:cloud,user:{username:name},ready:true,epoch:1};
  const calls=[],opened=[],sections=[];
  const make=tag=>({
    tag,children:[],dataset:{},attrs:{},
    append(...nodes){this.children.push(...nodes)},
    setAttribute(k,v){this.attrs[k]=String(v)},
    closest(){return {before:node=>sections.push(node)}}
  });
  const context={
    window:{},state,location:{hostname:'test.invalid'},
    document:{getElementById:()=>make('div'),createElement:make,documentElement:{dataset:{}}},
    studioRequester:()=>async path=>{calls.push(path);return options},
    openStudio:(...args)=>opened.push(args)
  };
  vm.runInNewContext(source.replace('return {active,start,reset,journal,back,latest};',
    'return ()=>{epoch=state.epoch;return publicExamples()};'),context);
  return {state,calls,opened,sections,load:context.window.UnifiedHealth};
}
const ids=['nsrdb','svdb_801','mitdb_105','afdb','mitdb_101'];
const catalog={cases:{sim:'合成心电',real:'历史实采回放',...Object.fromEntries(ids.map(key=>[key,'公开 · '+key]))},public_cases:ids};
function buttons(node){return (node.tag==='button'?[node]:[]).concat((node.children||[]).flatMap(buttons))}
test('only demo on the unified cloud requests public shortcuts',async()=>{
  for(const config of [{cloud:false},{name:'other'},{name:'demo2'}]){
    const c=page({...config,options:catalog});await c.load();
    assert.deepEqual(c.calls,[]);assert.equal(c.sections.length,0);
  }
});
test('show verified catalog entries only, open a public report without a session ID',async()=>{
  const c=page({options:catalog});await c.load();
  assert.deepEqual(c.calls,['options']);assert.equal(c.sections.length,1);
  const picks=buttons(c.sections[0]).filter(b=>b.dataset.publicExample);
  assert.deepEqual(picks.map(b=>b.dataset.publicExample),['mitdb_105','nsrdb','svdb_801','afdb','mitdb_101']);
  assert.equal(c.opened.length,0);picks[0].onclick();
  assert.deepEqual(c.opened,[[null,null,null,'mitdb_105']]);
  c.state.epoch++;picks[1].onclick();assert.equal(c.opened.length,1);
});
test('missing clips and late responses after signout do not render stale shortcuts',async()=>{
  const empty=page({options:{...catalog,public_cases:[]}});await empty.load();assert.equal(empty.sections.length,0);
  const sparse=page({options:{...catalog,public_cases:['nsrdb']}});await sparse.load();
  assert.deepEqual(buttons(sparse.sections[0]).map(b=>b.dataset.publicExample).filter(Boolean),['nsrdb']);
  let deliver;
  const c=page({options:new Promise(r=>{deliver=r})});
  const load=c.load();c.state.epoch++;deliver(catalog);await load;assert.equal(c.sections.length,0);
});
