const {test}=require('node:test');
const assert=require('node:assert/strict');
const file='../course/web/screening.js';
test('public review links match actual peaks and never span gaps',async()=>{
  const {reviewPoints}=await import(file);
  const peaks=[{r:360,segment:0},{r:720,segment:0,rr:1000},{r:900,segment:0,rr:500},
               {r:2900,segment:1},{r:3350,segment:1,rr:1250},{r:3800,segment:1,rr:1250}];
  const points=reviewPoints(peaks);
  assert.deepEqual(points.map(p=>p.r),[720,3350]);
  assert.match(points[0].intervals,/1000 → 500/);
  assert.match(points[1].intervals,/1250 → 1250/);
  assert.deepEqual(reviewPoints(peaks.slice(1,4)),[]);
  assert.deepEqual(reviewPoints([]),[]);
  peaks[1].model={label:'S'};peaks[4].model={label:'V'};
  const marked=reviewPoints(peaks);
  assert.match(marked[0].kind,/室上性/);assert.match(marked[1].kind,/室性/);
  assert.deepEqual(marked.map(p=>p.r),[720,3350]);
});
const sample={source:'公开回放',rate:72,usable:58,quality:98,intervals:70,pairs:68,changes:18,classes:{N:385,S:2,V:14}};
test('review separates predictions, rate reference, variability and next steps',async()=>{
  const {screening}=await import(file);
  const s=screening(sample);
  assert.match(s.title,/公开回放/);
  assert.match(s.basis,/疑似室性异位.*14.*室上性异位.*2/);
  assert.match(s.summary,/早搏.*提前/);
  assert.doesNotMatch(s.summary+s.action,/模型|原库|复核|14 搏/);
  assert.match(s.basis,/68.*18/);
  assert.match(s.basis,/401/);
  assert.match(s.basis,/成人静息.*范围内/);
  assert.match(s.action,/心慌/);
  assert.doesNotMatch(s.summary,/确诊|房颤|心脏正常/);
  for(const [rate,expected] of [[59.9,'偏低'],[60,'范围内'],[100,'范围内'],[100.1,'偏高']]){
    assert.ok(screening({...sample,rate}).basis.includes(expected));
  }
});
test('short or poor records, missing classifications and simulated signals never imply a diagnosis',async()=>{
  const {screening}=await import(file);
  for(const change of [{rate:null},{usable:9.9},{quality:79.9},{intervals:4}]){
    const s=screening({...sample,...change});
    assert.match(s.summary,/不足/);
    assert.doesNotMatch(s.summary+s.basis,/异位|偏高|范围内|14 搏/);
  }
  const sim=screening({...sample,source:'模拟测量'});
  assert.match(sim.summary,/模拟/);
  assert.doesNotMatch(sim.summary+sim.basis,/室性|未发现|正常/);
  assert.match(screening({...sample,classes:{N:0,V:0,S:0}}).summary,/未完成/);
  assert.match(screening({...sample,classes:{N:45,V:0,S:0}}).summary,/不能排除/);
  assert.match(screening({...sample,pairs:2,changes:0}).basis,/节律.*不足/);
  assert.match(screening({...sample,changes:0}).basis,/较平稳/);
});
test('consent shows every field and refuses unknown or missing data',async()=>{
  const {consentText}=await import(file);
  const info={scope:'patient-v3',provider:'example.test',model:'model',metrics:{
    source:'实采',seconds:60,usable_seconds:58,mean_bpm:73.2,quality_percent:97,
    rr_pairs:65,rr_over_50ms:9,classified:57,s_beats:3,v_beats:4}};
  const prompt=consentText(info);
  for(const value of Object.values(info.metrics))assert.ok(prompt.includes(String(value)));
  assert.match(prompt,/室上性.*3.*室性.*4/);
  assert.equal(consentText({...info,scope:undefined}),null);
  assert.equal(consentText({...info,metrics:{...info.metrics,diary:'secret'}}),null);
  assert.equal(consentText({...info,metrics:{source:'实采'}}),null);
  const {s_beats,v_beats,classified,...summary}=info.metrics;
  assert.equal(consentText({...info,metrics:{...summary,source:'模拟'}}),null);
  assert.equal(consentText({...info,metrics:{...info.metrics,source:'模拟'}}),null);
});

test('public permission rejects reference counts and old consent',async()=>{
  const {consentText}=await import(file);
  const info={provider:'test',model:'test',scope:'patient-v3',metrics:{source:'公开回放',seconds:300,
    usable_seconds:298,quality_percent:99,mean_bpm:83.5,rr_pairs:411,rr_over_50ms:38,
    classified:401,s_beats:2,v_beats:14,reference_total:417,reference_pvc:12}};
  assert.equal(consentText(info),null);
  assert.equal(consentText({...info,scope:'screening-v1'}),null);
  assert.equal(consentText({...info,metrics:{...info.metrics,source:'实采'}}),null);
  delete info.metrics.reference_pvc;
  assert.equal(consentText(info),null);
  delete info.metrics.reference_total;
  assert.match(consentText(info),/公开回放/);
  assert.equal(consentText({...info,scope:'report-v2'}),null);
});
