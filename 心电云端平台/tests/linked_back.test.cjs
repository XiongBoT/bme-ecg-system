const {test}=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm');
const source=require('node:fs').readFileSync(require('node:path').join(__dirname,'../android/link.js'),'utf8');
function back(elements,dialog){
  const window={addEventListener(){}};
  const document={addEventListener(){},querySelector:()=>dialog,getElementById:id=>elements[id]};
  vm.runInNewContext(source,{window,document,location:{hostname:'workbench.invalid'}});
  return window.ecgLinkedBack();
}
test('paired back dismisses a dialog before a report and restores the records tab',()=>{
  const hits=[],actions={closeStudio:{click:()=>hits.push('close')},back:{hidden:true}};
  const ui={'studio-root':{shadowRoot:{getElementById:id=>actions[id]}},
    'workspace-shell':{dataset:{mobileView:'results'}},'back-records':{click:()=>hits.push('list')}};
  assert.equal(back(ui,{close:()=>hits.push('dialog')}),true);
  assert.equal(back(ui),true);
  ui['studio-root'].hidden=true;
  assert.equal(back(ui),true);
  assert.deepEqual(hits,['dialog','close','list']);
  ui['workspace-shell'].dataset.mobileView='records';
  assert.equal(back(ui),false);
});
test('back in a local replay report returns to its preview before leaving the studio',()=>{
  let hit='';
  const buttons={closeStudio:{click:()=>hit='exit'},study:{hidden:false},back:{click:()=>hit='preview'}};
  assert.equal(back({'studio-root':{shadowRoot:{getElementById:id=>buttons[id]}}}),true);
  assert.equal(hit,'preview');
});
