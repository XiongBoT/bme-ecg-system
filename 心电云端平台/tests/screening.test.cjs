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
test('the three intervals surrounding a mark cannot span a break or an absent reading',async()=>{
  const {adjacentIntervals}=await import(file);
  const peaks=[719.6,400,1020].map(rr=>({rr,segment:2}));
  assert.deepEqual(adjacentIntervals(peaks,1),[720,400,1020]);
  assert.equal(adjacentIntervals(peaks,0),null);
  assert.equal(adjacentIntervals(peaks,2),null);
  peaks[2].segment=3;
  assert.equal(adjacentIntervals(peaks,1),null);
  peaks[2]={rr:null,segment:2};
  assert.equal(adjacentIntervals(peaks,1),null);
});
test('explanation links only to reviewed S or V peaks in this eligible segment',async()=>{
  const {reviewMarks}=await import(file);
  const peaks=[{r:10},{r:30,model:{label:'N'}},{r:40,model:{label:'S'}},
    {r:45,model:{label:'V'}},{r:50,model:{label:'V'}},{r:52,model:{label:'?'}}];
  assert.deepEqual(reviewMarks(sample,peaks,50),[2,3]);
  for(const change of [{source:'模拟测量'},{usable:9.5},{quality:79},{intervals:3},{rate:null},
                       {classes:{N:2,S:0,V:0}}]){
    assert.deepEqual(reviewMarks({...sample,...change},peaks,50),[]);
  }
});
test('AI paragraphs keep patient actions and the local urgent message separate',async()=>{
  const {adviceParts}=await import(file);
  const text='公开回放\n\n可能是什么情况　可能是早搏。\n\n可能的诱因　睡眠不足。\n\n现在怎么做　记录时间。\n\n什么时候就医　反复心慌。\n\n就医提醒　请呼叫当地急救服务。';
  const parts=adviceParts(text);
  assert.equal(parts.context,'公开回放');
  assert.equal(parts.steps[0].body,'可能是早搏。');
  assert.equal(parts.steps[1].title,'现在怎么做');
  assert.equal(parts.urgent,'请呼叫当地急救服务。');
  assert.equal(parts.steps.length,4);
  assert.equal(adviceParts('信息不足。').context,'信息不足。');
});
test('a guided report separates measured findings, generated wording, routine and urgent care',async()=>{
  const {adviceParts}=await import(file);
  const guide={finding:'401 次中有 16 次被标为可能提前。',summary:'有效 298 秒',focus:'留意心慌时间。'};
  const text=['公开回放','怎么看平均值？　有些心跳可能提前。','怎么看待这次结果　平均值有局限。',
    '现在怎么做　记下持续多久。','就诊时可以问　是否要做更长时间的监测？','什么时候看医生　反复心慌时预约。',
    '本段数据　已分类 401 搏。','就医提醒　持续不缓解请呼叫急救服务。'].join('\n\n');
  const parts=adviceParts(text,guide);
  assert.deepEqual(parts.reading,{
    finding:guide.finding,summary:guide.summary,focus:guide.focus,
    title:'怎么看平均值？',meaning:'有些心跳可能提前。',reason:'平均值有局限。',
    action:'记下持续多久。',question:'是否要做更长时间的监测？',
    visit:'反复心慌时预约。',data:'已分类 401 搏。'
  });
  assert.equal(parts.urgent,'持续不缓解请呼叫急救服务。');
  assert.equal(parts.context,'公开回放');
  const tips=['如果喝咖啡后心慌，可把下午那杯换成白水。','若经常晚睡，可设定睡前提醒。'];
  const addDaily=message=>text.replace('现在怎么做','日常可以怎么做　'+message+'\n\n现在怎么做');
  for(const examples of [tips,tips.slice(1)]){
    const newer=adviceParts(addDaily(examples.join('')),guide);
    assert.deepEqual(newer.reading,{...parts.reading,daily:examples});
    assert.equal(newer.urgent,parts.urgent);
  }
  const incomplete=adviceParts(addDaily(''),guide);
  assert.equal(incomplete.reading,undefined);
  assert.equal(incomplete.urgent,parts.urgent);
  for(const [source,metadata] of [[text,undefined],[text,{...guide,focus:''}],
      [text.replace('什么时候看医生','其他说明'),guide],[text+'\n\n更多信息　记录尚不完整。',guide]]){
    const legacy=adviceParts(source,metadata);
    assert.equal(legacy.reading,undefined);
    assert.ok(legacy.steps.some(s=>s.body==='反复心慌时预约。'));
    assert.equal(legacy.urgent,parts.urgent);
  }
});
test('the consent preview explains the finding without hiding technical detail or overriding signal limits',async()=>{
  const {screening}=await import(file);
  const guide={finding:'401 次心跳中，有 16 次可能提前。',focus:'留意心慌时间。',summary:'有效 58 秒'};
  for(const source of ['公开回放','本人实采']){
    const local=screening({...sample,source},guide);
    assert.equal(local.summary,guide.finding);
    assert.equal(local.action,guide.focus);
    assert.match(local.basis,/室性.*14.*室上性.*2/);
  }
  for(const change of [{source:'模拟测量'},{source:'历史回放'},{usable:8},{quality:42}]){
    const local=screening({...sample,...change},guide);
    assert.notEqual(local.summary,guide.finding);
    assert.notEqual(local.action,guide.focus);
  }
});
test('personal review separates predictions, rate reference, variability and next steps',async()=>{
  const {screening}=await import(file);
  const s=screening({...sample,source:'本人实采'});
  assert.match(s.title,/本人实采/);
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

test('public teaching notes describe actual markers and avoid addressing a patient',async()=>{
  const {screening}=await import(file);
  const both=screening(sample);
  assert.match(both.title,/公开回放/);
  assert.match(both.summary,/401.*室上性.*2.*室性.*14/);
  assert.match(both.action,/两类/);
  for(const [S,V] of [[0,0],[1,0],[0,3],[2,14]]){
    const {summary,action}=screening({...sample,classes:{N:200,S,V}});
    assert.doesNotMatch(summary+action,/心慌|如有|就医|你有|确诊|正常心电/);
    if(S&&!V)assert.match(summary,/室上性.*1/);
    if(V&&!S)assert.match(summary,/室性.*3/);
    if(!S&&!V)assert.match(action,/间隔/);
  }
  assert.match(screening({...sample,pairs:0,changes:0}).action,/不足/);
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
