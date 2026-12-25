const {test}=require('node:test');
const assert=require('node:assert/strict');
const screening='../course/web/screening.js';
const plots='../course/web/plots.js';
const record={source:'公开回放',rate:80,quality:96,usable:29,intervals:39,pairs:36,changes:4,classes:{N:34,S:1,V:1}};
const peaks=[
  {r:360,segment:0},{r:540,rr:500,segment:0,model:{label:'S'}},{r:900,rr:1000,segment:0},
  {r:1080,segment:1},{r:1350,rr:750,segment:1,model:{label:'V'}},{r:1530,rr:500,segment:1}
];
test('local report and AI review use identical peaks, retain RR order and label the denominator',async()=>{
  const {reviewPoints,stripEvidence}=await import(screening);
  const result=stripEvidence(record,peaks,1800);
  assert.deepEqual(result.strips.map(x=>[x.r,x.before,x.after]),[[540,500,1000],[1350,750,500]]);
  assert.deepEqual(result.strips.map(x=>x.neighbours),[[360,900],[1080,1530]]);
  assert.deepEqual(result.strips.map(x=>x.r),reviewPoints(peaks).map(x=>x.r));
  assert.match(result.detail,/36.*4.*11\.1%/);
  assert.match(result.detail,/36 搏.*S 1.*V 1/);
  assert.match(result.strips[0].kind,/室上/);
  assert.match(result.strips[1].kind,/室性/);
  assert.equal(stripEvidence({...record,source:'本人实采'},peaks,1800).strips.length,2);
});
test('do not suggest a comparison for a simulation, insufficient data or unavailable positions',async()=>{
  const {stripEvidence}=await import(screening);
  for(const change of [{source:'模拟测量'},{quality:79.99},{rate:null},{usable:9},{intervals:4},{pairs:0}]){
    assert.equal(stripEvidence({...record,...change},peaks,1800),null);
  }
  assert.equal(stripEvidence(record,[],1800),null);
  assert.equal(stripEvidence(record,peaks,900),null);
  assert.equal(stripEvidence(record,peaks,1530).strips.length,1);
});
test('RR comparisons cannot bridge invalid peaks, missing segments or reverse time',async()=>{
  const {reviewPoints}=await import(screening);
  for(const change of [{segment:1},{r:360},{rr:0},{rr:-1},{rr:NaN},{r:500.5}]){
    assert.deepEqual(reviewPoints([peaks[0],{...peaks[1],...change},peaks[2]]),[]);
  }
  assert.deepEqual(reviewPoints(peaks.slice(0,3).map(p=>({...p,segment:undefined}))),[]);
  assert.deepEqual(reviewPoints([{...peaks[0],r:-1},peaks[1],peaks[2]]),[]);
});
test('a pure timing comparison is not evidence of a marked beat or a normal rhythm',async()=>{
  const {stripEvidence}=await import(screening);
  const noMarks=peaks.map(({model,...peak})=>peak);
  const r=stripEvidence({...record,classes:{N:0,S:0,V:0},changes:0},noMarks,1800);
  assert.match(r.strips[0].kind,/间隔差最大/);
  assert.match(r.detail,/未完成.*分类/);
  assert.doesNotMatch(r.detail,/正常|室性|早搏/);
  assert.equal(r.strips[1].r,1350);
});
test('common ADC range, fixed horizontal centering, blank padding and a line break at gaps',async()=>{
  const {stripTraces}=await import(plots);
  const data=Array(3600).fill(0),frames=Array.from({length:100},()=>['good']);
  data[180]=100;data[3420]=50;data[400]=null;
  frames[8]=['flat'];
  const traces=stripTraces([{r:180,neighbours:[60,300]},{r:3420,neighbours:[3300,3550]}],data,frames,3600);
  assert.deepEqual(traces.map(t=>t.guides),[[780],[780,1030]]);
  assert.equal(traces[0].samples[900],100);
  assert.equal(traces[1].samples[900],50);
  assert.equal(traces[0].samples[0],null);
  assert.equal(traces[1].samples[1799],null);
  assert.equal(traces[0].samples[900+108],null);
  assert.equal(traces[0].samples[900+220],null);
  assert.deepEqual(traces.map(x=>x.bounds),[[0,100],[0,100]]);
  assert.equal(stripTraces([{r:180}],data,frames,360)[0].samples[900+181],null);
  assert.deepEqual(stripTraces([{r:290}],data,frames,3600),[]);
});
