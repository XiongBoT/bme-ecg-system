const {test}=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm');
const source=require('node:fs').readFileSync(require('node:path').join(__dirname,'../android/link.js'),'utf8');
function back(elements,dialog,lifeClose){
  const window={addEventListener(){}};
  const document={addEventListener(){},querySelector:selector=>selector==='.hl-dialog-content .hl-dialog-close'?lifeClose:dialog,getElementById:id=>elements[id]};
  vm.runInNewContext(source,{window,document,location:{hostname:lifeClose?'heartlife.invalid':'workbench.invalid'}});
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
  const buttons={closeStudio:{click:()=>hit='exit'},study:{hidden:false,classList:{contains:()=>false},querySelector:()=>null},back:{click:()=>hit='preview'}};
  assert.equal(back({'studio-root':{shadowRoot:{getElementById:id=>buttons[id]}}}),true);
  assert.equal(hit,'preview');
});

test('back dismisses a HeartLife confirmation without leaving the page',()=>{
  let closed=false;
  assert.equal(back({},null,{click(){closed=true}}),true);
  assert.equal(closed,true);
});

test('report back leaves professional mode and collapses the waveform before closing',()=>{
  let technical=true,closed=false;
  const wave={open:true};
  const buttons={study:{hidden:false,classList:{contains:()=>technical},querySelector:()=>wave.open?wave:null},
    'summary-mode':{click:()=>technical=false},closeStudio:{click:()=>closed=true}};
  const ui={'studio-root':{shadowRoot:{getElementById:id=>buttons[id]}}};
  assert.equal(back(ui),true);assert.equal(technical,false);assert.ok(wave.open);
  assert.equal(back(ui),true);assert.equal(wave.open,false);assert.equal(closed,false);
  assert.equal(back(ui),true);assert.ok(closed);
});

function cloudBack(elements,health){
  const activity=require('node:fs').readFileSync(require('node:path').join(__dirname,
    '../android/src/com/xiongbot/ecgrecords/MainActivity.java'),'utf8');
  // Exercise the fixed JavaScript that the cloud WebView dispatches on Android Back.
  const go=activity.split('private void goBack() {')[1];
  const code=go.split('web.evaluateJavascript(')[1].split(', value ->')[0]
    .split(/\s*\+\s*/).map(s=>JSON.parse(s.trim())).join('');
  const document={querySelector:()=>null,getElementById:id=>elements[id]};
  return vm.runInNewContext(code,{document,window:{UnifiedHealth:health}});
}

test('Android Back cancels the report AI request before navigating, in cloud and paired modes',()=>{
  for(const dispatch of [cloudBack,back]){
    const hits=[];
    const dialog={open:true,close:()=>hits.push('cancel')};
    const controls={'ai-confirm':dialog,closeStudio:{click:()=>hits.push('exit')}};
    const host={shadowRoot:{getElementById:id=>controls[id]}};
    assert.equal(dispatch({'studio-root':host}),true);
    assert.deepEqual(hits,['cancel']);
  }
});

test('cloud Back returns from a heartbeat to the summary, then to records without leaving the app',()=>{
  let technical=true;
  const hits=[];
  // The 105 summary automatically opens the signal overview below the advice.
  const controls={study:{classList:{contains:()=>technical},querySelector:()=>({open:true})},
    'summary-mode':{click:()=>{technical=false;hits.push('summary')}},
    closeStudio:{click:()=>hits.push('records')}};
  const ui={'studio-root':{shadowRoot:{getElementById:id=>controls[id]}}};
  assert.equal(cloudBack(ui),true);
  controls.closeStudio.disabled=true;
  assert.equal(cloudBack(ui),true);
  assert.deepEqual(hits,['summary']);
  controls.closeStudio.disabled=false;
  assert.equal(cloudBack(ui),true);
  assert.deepEqual(hits,['summary','records']);
  ui['studio-root'].hidden=true;
  assert.equal(cloudBack(ui,{back:()=>true}),true);
  assert.equal(cloudBack(ui),false);
});
