'use strict';
import {renderScreening,consentText,reviewPoints,stripEvidence,reviewMarks,adviceParts,adjacentIntervals} from './screening.js';
import {bindPlots,renderStrips} from './plots.js';

export function mountStudio(root,bridge=null){
const $=id=>root.getElementById(id);
const {blue,teal,red,fix,clock,clamp,stateText,surface,chart,drawWave,drawTrack,spark,pointer}=bindPlots($);
const life=new AbortController();
let savedId=bridge?.record||null;
let viewing=!!savedId;
if(bridge){
  if(bridge.live){
    $('watch').querySelector('h1').textContent='模拟测量';
    $('watch').querySelector('small').textContent=bridge.live.device_id?'同步测量 · '+bridge.live.device_id:'同步测量';
  }
  $('localLabel').hidden=true;
  if(bridge.paired){
    $('back').style.display='none'; // Native back still dispatches the preview action.
    $('full').hidden=true;
  }
  $('closeStudio').hidden=!!bridge.paired;
  $('closeStudio').onclick=()=>bridge.exit(savedId);
  $('nav').querySelector('[data-page="history"]').hidden=true;
  $('nav').querySelector('[data-page="watch"]').hidden=viewing;
  if(viewing){
    $('watch').hidden=true;
    $('back').hidden=true;
    $('save').hidden=true;
  }
}
const publicKinds=new Set();
let data,summary,cases,planned=1800,mode='real',running=false,busy=false,startTime,playingId,
    page='watch',tick=0,point=0,active=-1,limit=0,preview=true,saved=false,stamp='',expert=true;
const measured=d=>d.kind==='real'||Boolean(d.public_source);
function sourceLabel(src){
  return `PhysioNet · ${src.database} ${src.record} · ${src.channel} · ${src.hz} → 360 Hz · 原记录起点 +${src.offset} 秒`;
}
const sampleCount=()=>Math.min(limit*36,data.raw.length);
const pct=v=>fix(v*100,1)+'%';
const item=(label,value,unit='',note='')=>`<div class="tile">${label}<strong>${value} <i>${unit}</i></strong><small>${note}</small></div>`;
const table=(heads,rows)=>`<div class="scroll"><table><thead><tr>${heads.map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
function notice(msg=''){$('notice').hidden=!msg;$('notice').textContent=msg}
async function api(path,method='GET'){
  if(method==='GET' && /^(case|record)\//.test(path) && !path.includes('?'))path+='?compact=true';
  if(bridge)return bridge.request(path,method);
  const r=await fetch('/api/'+path,{method,headers:{'X-ECG-Course':'1'}});
  if(!r.ok){const error=await r.json().catch(()=>({}));throw Error(typeof error.detail==='string'?error.detail:'本机服务暂时不可用')}
  return r.json();
}
function lock(on){
  busy=on;
  if(bridge)$('closeStudio').disabled=running||on;
  $('kind').disabled=running||on;
  root.querySelectorAll('[data-min]').forEach(b=>{
    b.disabled=running||on||(mode==='real'&&b.dataset.min==='5');
    b.classList.toggle('on',Number(b.dataset.min)*600===planned);
  });
  $('nav').querySelectorAll('button').forEach(b=>b.disabled=running||on||(b.dataset.page==='study'&&!summary));
  $('example').disabled=running||on||!data;
  $('play').disabled=on||viewing;
  $('play').textContent=on?'正在处理…':running?(data?.public_source?'结束并查看报告':'结束并保存'):data?(bridge?.device?'▶  开始模拟测量':'▶  开始回放'):'重试载入';
  $('play').classList.toggle('stop',running);
}
async function task(fn){
  if(busy||running)return;
  notice();lock(true);
  try{await fn()}catch(e){notice(e.message+'。请检查工作台连接后重试。')}
  finally{lock(false)}
}
function display(name){
  page=name;
  for(const el of root.querySelectorAll('main>section'))el.hidden=el.id!==page;
  root.querySelectorAll('[data-page]').forEach(b=>b.classList.toggle('on',b.dataset.page===page));
  window.scrollTo(0,0);
}
async function loadCase(){
  savedId=null;
  mode=$('kind').value;
  if(mode==='real'&&planned>1800)planned=1800;
  data=summary=null;preview=true;saved=false;stamp='';
  lock(true);
  $('origin').textContent=cases[mode];
  $('caseHint').textContent=publicKinds.has(mode)?'公开数据库回放 · 不写入个人记录':mode==='real'?'原记录 3 分钟 · 不循环拼接':mode==='flat'?'合成信号 · 20–25 秒模拟平直':'合成信号 · 心率随时间变化';
  $('advice').textContent='正在计算波形和心搏，请稍候…';
  $('status').textContent='准备中';$('badge').textContent='正在载入';
  for(const id of ['bpm','rr','count','quality','classified','clock'])$(id).textContent='—';
  for(const id of ['raw','clean','spark','track'])surface(id);
  $('trackHint').textContent='正在准备波形与检测结果…';$('progress').value=0;$('total').textContent=clock(planned/10);
  data=await api(`case/${mode}/${planned}`);
  if(data.public_source)$('caseHint').textContent=sourceLabel(data.public_source)+' · 不计入个人记录';
  summary=data;tick=Math.min(data.ticks,150);playingId=crypto.randomUUID();
  drawWatch();
}
function drawWatch(){
  if(!data)return;
  const n=data.frames.length,k=clamp(tick,1,n),frame=data.frames[k-1],s=frame[0];
  const endSample=running?clamp(Math.floor((performance.now()-startTime)*.36),0,n*36):tick*36;
  const len=Number($('scale').value)*360,start=Math.max(0,endSample-len),end=start+len;
  const visible=expert&&$('showR').checked?data.peaks.filter(p=>p.seen<=endSample):[];
  if(expert)drawWave('raw',data.raw,start,end,[],blue,-1,endSample);
  drawWave('clean',data.filtered,start,end,visible,teal,-1,endSample);
  $('badge').textContent=bridge?.live?'同步测量中':preview?'片段预览':running?'回放中 · 1×':'回放结束';
  $('clock').textContent=clock(tick/10);
  $('total').textContent=bridge?.live&&!expert?'剩余 '+clock(Math.ceil((n-tick)/10)):clock(n/10);
  $('progress').value=tick/n;
  $('status').textContent=stateText[s]||'等待信号';
  $('bpm').textContent=fix(frame[1],1);
  $('rr').innerHTML=fix(frame[2],0)+' <i>ms</i>';
  $('count').textContent=frame[4];$('quality').textContent=pct(frame[3]/(k*36));
  $('classified').textContent=measured(data)?frame[5]:'—';
  $('advice').textContent=s==='flat'?'信号平直，已暂停心率显示。恢复后将重新积累心搏。':
    s==='recovering'?'干扰结束，等待连续稳定的信号。':s!=='good'?'正在检查信号质量，尚不能显示心率。':
    !measured(data)?'合成信号仅显示波形与心率，不参与心搏分类。':
    frame[5]?'已启用 CardioEdgeAI 逐搏分类。结果仅供研究。':'正积累相邻心搏和分类所需的上下文。';
  if(data.public_source?.afib.some(([a,b])=>a<=tick/10&&tick/10<b)){
    $('advice').textContent='原库人工标注 · 当前为房颤区间。模型仅输出逐搏分类。';
  }
  $('trackHint').textContent=preview?'预览前 15 秒 · 点击开始后从头回放':`质量通过 ${fix(frame[3]/360)} 秒 · 已播放 ${fix(tick/10)} 秒`;
  if(!expert&&bridge?.live){
    $('advice').textContent=s==='flat'?'信号受到干扰，心率暂时不可用。':s==='good'?
      '可以随时提前结束，记录会自动保存。':'正在等待信号稳定…';
  }
  if(expert){drawTrack('track',data.frames,tick);spark(data.frames,tick)}
}
let lastPaint=0, deadlineTimer;
function animate(now){
  if(!running)return;
  if(now-lastPaint>=30){
    tick=clamp(Math.floor((now-startTime)/100),0,data.ticks);drawWatch();lastPaint=now;
    if(tick>=data.ticks){finish();return}
  }
  requestAnimationFrame(animate);
}
async function saveReport(){
  $('save').disabled=true;
  try{
    if(data.public_source){
      summary=limit===data.ticks?data:await api(`summary/${data.kind}/${limit}`);
      return;
    }
    summary=await api(`save/${playingId}/${data.kind}/${limit}/${planned}`,'POST');
    savedId=summary.session_id||null;
    saved=true;stamp=new Date().toLocaleString('zh-CN',{hour12:false});$('save').textContent='已保存';
  }catch(error){
    if(!summary){
      display('study');
      for(const el of $('study').children)el.hidden=!el.classList.contains('heading');
      $('subtitle').textContent='已播放 '+fix(limit/10)+' 秒，'+(data.public_source?'报告载入失败。':'保存失败。')+'请保留此页面并重试。';
      $('print').hidden=true;
      $('save').textContent=data.public_source?'重试报告':'重试保存';
      $('save').hidden=false;
      $('save').onclick=()=>task(async()=>{await saveReport();openReport()});
    }
    throw error;
  }finally{$('save').disabled=saved}
}
function finish(){
  if(!running)return;
  clearTimeout(deadlineTimer);
  running=false;tick=clamp(Math.floor((performance.now()-startTime)/100),1,data.ticks);limit=tick;
  drawWatch();
  task(async()=>{
    // A failed request can be retried with the same ID and the same played length.
    summary=null;
    await saveReport();
    openReport();
  });
}
function play(){
  if(!data)return task(loadCase);
  if(running)return finish();
  savedId=null;running=true;preview=false;saved=false;stamp='';playingId=crypto.randomUUID();tick=0;summary=data;
  notice();lock(false);startTime=performance.now();requestAnimationFrame(animate);
  // Animation frames can pause when switching slides. Also check the deadline
  // from a timer so a background page can finish without waiting for a repaint.
  function due(){
    if(!running)return;
    const remaining=startTime+data.ticks*100-performance.now();
    if(remaining<=0)finish();
    else deadlineTimer=setTimeout(due,Math.ceil(remaining));
  }
  due();
}
function reportMode(review){
  $('study').classList.toggle('technical',review);
  $('summary-mode').setAttribute('aria-pressed',String(!review));
  $('review-mode').setAttribute('aria-pressed',String(review));
  $('review-content').hidden=!review;
  $('overview').hidden=review;
  const hasStrips=$('strip-list').childElementCount>0;
  $('strip-pair').hidden=review||!hasStrips;
  $('strip-return').hidden=!review||!hasStrips;
  drawReport();
}

$('strip-return').onclick=()=>{
  reportMode(false);
  const buttons=[...$('strip-list').children];
  const target=buttons.find(b=>Number(b.dataset.sample)===point)||buttons[0];
  target?.focus({preventScroll:true});
  $('strip-pair').scrollIntoView({block:'center'});
};
function inspectPeak(r){
  if(life.signal.aborted||page!=='study')return;
  reportMode(true);
  selectPoint(r,true);
  $('after').scrollIntoView({block:'center'});
}

$('summary-mode').onclick=()=>reportMode(false);
$('review-mode').onclick=$('inspect-snippet').onclick=()=>reportMode(true);

$('overview').ontoggle=()=>{
  if($('overview').open && summary && page==='study')overview();
};
$('signal-info').ontoggle=()=>{
  if($('overview').open&&$('signal-info').open&&summary&&page==='study')overview();
};
function overview(){
  const frames=data.frames.slice(0,limit);
  const n=sampleCount(),size=Math.min(n,1800);
  const start=clamp(point-Math.floor(size/2),0,n-size);
  $('overview-end').textContent=clock(n/360);
  $('snippet-time').textContent=fix(start/360,1)+' – '+fix((start+size)/360,1)+' 秒';
  const index=marks.indexOf(active),focus=index>=0?summary.peaks[active]:null;
  drawWave('snippet',data.filtered,start,start+size,focus?[focus]:[],teal,focus?.r);
  $('mark-controls').hidden=!marks.length;
  $('visit-questions').hidden=!focus;
  $('visit-mark').textContent=focus?
    '第 '+fix(focus.r/360,2)+' 秒的标记，能从原始心电图确认是提前心跳吗？还有哪些可能的解释？':'';
  const spacing=focus&&adjacentIntervals(summary.peaks,active);
  const comparison=$('beat-spacing');
  comparison.hidden=!spacing;
  comparison.replaceChildren();
  if(spacing){
    const names=['前一次间隔','到橙点的间隔','后一次间隔'];
    spacing.forEach((ms,i)=>{
      const cell=document.createElement('div'),number=document.createElement('strong');
      number.textContent=ms+' 毫秒';
      cell.append(names[i],number);
      comparison.append(cell);
    });
  }
  $('mark-prev').hidden=$('mark-next').hidden=marks.length<2&&!!focus;
  $('mark-position').textContent=focus?
    '疑似提前心搏  '+(index+1)+' / '+marks.length+'  ·  '+fix(focus.r/360,2)+' 秒':'回到疑似提前心搏';
  drawTrack('overview-track',frames,limit);
  const gaps=[];
  for(let i=0;i<frames.length;i++){
    const state=frames[i][0];
    if(['good','settling','collecting','recovering'].includes(state))continue;
    const last=gaps[gaps.length-1];
    if(last&&last.stop===i&&last.state===state)last.stop++;
    else gaps.push({start:i,stop:i+1,state});
  }
  const excluded=(n-frames[frames.length-1][3])/360;
  const reasons=gaps.slice(0,3).map(g=>fix(g.start/10,1)+'–'+fix(g.stop/10,1)+' 秒'+(stateText[g.state]||'信号受限'));
  $('quality-reason').textContent=(reasons.length?'检测到'+reasons.join('、')+(gaps.length>3?'等 '+gaps.length+' 段':'')+'。':'')+
    '按采样点计算，约 '+fix(excluded,1)+' 秒未计入可用时长，包含预热及质量未通过的部分。'+
    (summary.stats.mean_rate_bpm==null?'未获得足够的有效间期，心率留空。':'平均值只使用有效心搏间期。');
}

const savedAdvice=new WeakMap();
const unavailable={
  credentials:'AI 服务未通过授权，请检查服务设置。',
  balance:'AI 服务余额不足。',
  busy:'AI 服务繁忙，请稍后再试。',
  network:'连接 AI 服务超时或中断。',
  service:'AI 服务暂时无法响应。',
  format:'AI 返回的内容格式不完整。',
  content:'AI 建议未通过内容检查。'
};
let marks=[],adviceView=0;
function confirmAdvice(text){
  const dialog=$('ai-confirm');
  if(!dialog.showModal)return Promise.resolve(confirm(text));
  const [recipient,...lines]=text.split('\n');
  $('ai-destination').textContent=recipient;
  $('ai-fields').textContent=lines.slice(0,-1).join('\n');
  dialog.returnValue='cancel';
  return new Promise(resolve=>{
    dialog.addEventListener('close',()=>resolve(dialog.returnValue==='send'),{once:true});
    dialog.showModal();
  });
}
function presentAdvice(report,recordId,initial,endpoint){
  const view=++adviceView;
  const current=()=>adviceView===view&&summary===report&&savedId===recordId&&!life.signal.aborted;
  const ask=$('ask-ai'),panel=$('advice-panel'),status=$('ai-progress'),hint=$('insights-hint');
  const text=(tag,value)=>{const node=document.createElement(tag);node.textContent=value;return node};
  const state=savedAdvice.get(report)||{result:initial};
  savedAdvice.set(report,state);
  const provider=value=>value==='api.deepseek.com'?'DeepSeek':value;
  function reviewLinks(row){
    if(!endpoint?.startsWith('summary/'))return;
    for(const {r,kind,intervals} of reviewPoints(report.peaks)){
      const jump=text('button','回看 '+fix(r/360,2)+' 秒 · '+kind+' ');
      jump.type='button';
      jump.append(text('span',intervals));
      jump.onclick=()=>{if(current())inspectPeak(r)};
      row.classList.add('care-step');
      row.append(jump);
    }
  }
  function paragraph(title,message,tag='div'){
    const row=document.createElement(tag);
    if(title)row.append(text('strong',title));
    row.append(text('p',message));
    return row;
  }
  function showReading(body,reading,urgent){
    const first=paragraph('这次发现了什么',reading.finding);
    first.className='reading-finding';
    first.append(text('small',reading.summary));
    const care=paragraph('什么时候就医',urgent,'aside');
    care.append(text('p',reading.visit));
    const question=paragraph('就诊时可以问',reading.question);
    question.className='reading-question';
    const details=document.createElement('details');
    details.className='reading-details';
    details.append(text('summary','查看解读依据与本段数据'));
    body.append(first);
    if(reading.daily){
      const focus=text('p',reading.focus);
      focus.className='reading-focus';
      first.append(focus);
      const daily=document.createElement('div'),list=document.createElement('ul');
      daily.className='reading-daily';
      for(const tip of reading.daily)list.append(text('li',tip));
      daily.append(text('strong','日常可以怎么做'),list);
      body.append(paragraph(reading.title,reading.meaning),daily,
        paragraph('心慌时记下什么',reading.action));
      details.append(text('strong','平均心率能说明什么？'));
    }else{
      body.append(paragraph('可能意味着什么',reading.meaning),
        paragraph('需要留意什么',reading.focus),paragraph('接下来怎么做',reading.action));
      details.append(text('strong',reading.title));
    }
    details.append(text('p',reading.reason),text('p',reading.data));
    if(report.public_source){
      const src=report.public_source;
      details.append(text('p','仅供学习，不计入个人趋势及周报。'+sourceLabel(src)+' · '+src.license));
    }
    const links=document.createElement('div');
    reviewLinks(links);
    body.append(care,question,details);
    if(links.childElementCount)body.append(links);
  }
  function show(){
    const result=state.result;
    const ai=result?.mode==='AI 辅助解读';
    const ready=!!(result?.provider&&result.target&&endpoint&&bridge&&consentText(result));
    const failed=state.retry||result?.mode?.includes('暂不可用');
    $('advice-head').hidden=!result;
    $('insights-mode').textContent=ai?'AI 辅助解读':'本地解读';
    $('provider-name').textContent=ai?provider(result.provider)||'在线生成':ready?'可用 '+provider(result.provider):'';
    panel.classList.toggle('online',ai);
    panel.classList.remove('guided');
    $('insights').hidden=!ai;
    const body=$('insights-text');
    body.replaceChildren();
    hint.textContent='';
    if(ai){
      const {context,steps,reading,urgent}=adviceParts(result.text,result.guide);
      body.append(text('p',context));
      if(reading){
        panel.classList.add('guided');
        showReading(body,reading,urgent);
        hint.textContent='AI 只读取本次汇总。发现、关注点与就医提醒由工作台提供，心搏标记需医生确认。';
      }else{
        for(const {title,body:message} of steps){
          const row=paragraph(title,message);
          if(title==='本段数据')reviewLinks(row);
          body.append(row);
        }
        if(urgent)body.append(paragraph('何时需要立即求助 · 固定提醒',urgent,'aside'));
        hint.textContent='AI 只读取本次汇总。就医提醒由系统提供，心搏标记需医生确认。';
      }
    }else if(result){
      const detail=document.createElement('details');
      detail.append(text('summary',result.hint?.startsWith('模拟记录')?'模拟记录说明':'日常建议与就医提醒'),text('p',result.text));
      detail.open=!report.public_source&&result.text.includes('急救');
      body.append(detail);
      $('insights').hidden=false;
      hint.textContent=ready?'确认后仅发送汇总指标':result.hint||'';
      if(result.mode.includes('变化'))hint.textContent='配置或指标已变化，请重新打开报告。';
    }
    status.textContent=state.busy?'正在生成建议，可先查看本地结果。':
      failed?(unavailable[result?.reason]||'暂未获得可用的 AI 建议。')+'已保留本地解读。':'';
    ask.hidden=ai||!(ready||state.retry);
    ask.disabled=!!state.busy;
    ask.textContent=state.busy?'正在解读…':failed?'重新获取 AI 建议':'获取 AI 健康建议';
  }
  state.refresh=()=>{if(current())show()};
  show();
  ask.onclick=async()=>{
    if(!current()||state.busy||ask.hidden||ask.disabled)return;
    ask.disabled=true;
    try{
      if(state.retry){
        const fresh=(await api(endpoint)).insight;
        if(!current())return;
        state.result=fresh;
        state.retry=false;
        show();
      }
      const review=state.result;
      const prompt=review?.target&&consentText(review);
      if(!prompt||!await confirmAdvice(prompt)||!current()||page!=='study')return;
      state.busy=true;
      show();
      const result=await bridge.request(endpoint+'/coaching','POST',
        {consent:true,target:review.target,scope:review.scope});
      if(typeof result?.text!=='string'||!result.text.trim())throw Error('解读正文为空');
      state.result=result;
      state.retry=result.mode!=='AI 辅助解读';
    }catch{
      state.retry=true;
    }finally{
      state.busy=false;
      state.refresh();
    }
  };
}
function moveMark(delta){
  if(!marks.length)return;
  const index=marks.indexOf(active);
  active=marks[index<0?0:(index+delta+marks.length)%marks.length];
  point=summary.peaks[active].r;
  $('overview').open=true;
  overview();
}
$('mark-prev').onclick=()=>moveMark(-1);
$('mark-next').onclick=()=>moveMark(1);
$('jump-mark').onclick=()=>{
  reportMode(false);
  moveMark(0);
  $('overview').scrollIntoView({block:'nearest'});
};
function openReport(){
  display('study');limit=summary.ticks;
  $('overview').open=false;
  if(bridge && (viewing || bridge.live))$('nav').hidden=true;
  for(const el of $('study').children)el.hidden=false;
  $('print').hidden=!!bridge?.paired;
  $('stage').value='filtered';
  if(bridge?.journal){
    const diary=$('report-journal') || document.createElement('button');
    diary.id='report-journal';
    diary.textContent='当天日记';
    diary.hidden=!savedId;
    diary.onclick=()=>bridge.journal(savedId,data.stamp);
    $('print').after(diary);
  }
  const src=summary.public_source;
  $('summary-mode').textContent=src?'回放摘要':'个人摘要';
  $('save').hidden=viewing||Boolean(bridge?.live)||Boolean(src);
  $('back').hidden=viewing||Boolean(bridge?.live);
  $('report-heading').textContent=src?'公开心电回放报告':data.original?'本人心电记录':data.kind==='real'?'历史回放报告':'模拟测量报告';
  $('report-source').textContent=src?'公开回放':data.original?'个人记录':data.kind==='real'?'历史回放':'合成信号';
  $('save').onclick=()=>task(saveReport);
  $('save').textContent=saved?'已保存':bridge?'保存到我的记录':'保存到回放记录';$('save').disabled=saved;
  $('subtitle').textContent=`${data.label||cases[data.kind]} · ${fix(limit/10)} 秒 / 计划 ${planned/10} 秒 · ${data.interrupted?'中断恢复':limit<planned?'提前结束':preview?'全段分析':'已完成'} ${stamp?' · '+stamp:''}`;
  if(data.original){
    $('subtitle').textContent='本人记录 · '+fix(data.raw.length/360,2)+' 秒 · '+stamp;
  }
  const s=summary,rr=s.stats,beats=s.peaks,real=measured(data),ct=s.counts;
  if(src)$('subtitle').textContent=cases[data.kind]+' · '+fix(limit/10)+' 秒 · 仅供学习';
  $('summary').innerHTML=item('平均心率',fix(rr.mean_rate_bpm),'次/分',`范围 ${fix(s.low,0)} – ${fix(s.high,0)} 次/分`)+
    item('质量通过率',pct(s.quality),'',`通过 ${fix(s.quality*sampleCount()/360)} 秒 · 含预热限制`)+
    item('检出 R 峰',beats.length,'个',`有效 RR 间期 ${rr.intervals} 个`)+
    item('完成模型分类',real?ct.N+ct.S+ct.V:'—',real?'搏':'',real?`N ${ct.N}　S ${ct.S}　V ${ct.V}`:'合成数据不分类');
  const seconds=sampleCount()/360,usable=s.quality*seconds;
  const flat=data.frames.slice(0,limit).some(f=>f[0]==='flat');
  const prior=data.previous;
  const review=src?summary.insight:summary.insight||data.insight;
  const endpoint=src?'summary/'+data.kind+'/'+summary.ticks:savedId?'record/'+savedId:null;
  presentAdvice(summary,savedId,review,endpoint);
  $('comparison').hidden=!prior;
  $('comparison').textContent=prior?'上次同类模拟测量（'+new Date(prior.stamp).toLocaleString('zh-CN',{hour12:false})+'）持续 '+
    fix(prior.seconds)+' 秒，质量通过率为 '+pct(prior.quality)+'，本次为 '+pct(s.quality)+'。两次仅比较信号质量。':'';
  $('recommendation').textContent=data.interrupted?'服务中断后仅保留已确认的片段。需要完整记录时，请重新发起测量。':
    flat&&!real?'可切换到“合成心电”再测一次，对照平直干扰对可用时长的影响。':
    rr.mean_rate_bpm==null?(data.original?'可重新测量并保持电极接触稳定。':'可选择更长的片段，等待信号稳定后再查看。'):
    '';
  if(src){
    const spans=src.afib.map(([a,b])=>a+'–'+b+' 秒').join('、');
    $('recommendation').textContent=spans?'原库人工标注的房颤区间（相对本段起点）为 '+spans+'。N / S / V 是模型逐搏分类，不能用于判断房颤。':
      '';
  }
  const section=$('personal-result');
  const source=src?'公开回放':!real?'模拟测量':data.origin==='serial'?'本人实采':'历史回放';
  const values={source,rate:rr.mean_rate_bpm,quality:100*s.quality,usable,classes:ct,
    intervals:rr.intervals,pairs:rr.successive_pairs,changes:Math.round(rr.successive_pairs*rr.prr50_percent/100)};
  renderScreening(section,values,review?.guide);
  const evidence=stripEvidence(values,beats,sampleCount());
  renderStrips($,evidence,data.filtered,data.frames,sampleCount(),r=>{
    if(summary===s)inspectPeak(r);
  });
  marks=reviewMarks(values,beats,sampleCount());
  $('signal-info').open=!marks.length;
  $('visit-questions').open=false;
  $('jump-mark').hidden=!marks.length;
  if(src){
    section.querySelector('details').append('公开回放不计入个人趋势及周报。'+sourceLabel(src)+' · '+src.license);
    const note=$('recommendation');
    $('review-content').prepend(note);
  }else $('comparison').after($('recommendation'));
  const missing=Object.entries(beats.reduce((acc,p)=>{if(p.reason)acc[p.reason]=(acc[p.reason]||0)+1;return acc},{}))
    .map(([reason,count])=>reason+' '+count+' 搏').join('，');
  $('classes').innerHTML=real?`<b>心搏关联</b>　${s.matched} 搏已匹配 · ${beats.length-s.matched} 搏无对应分类 · 模型主动拒绝 ${s.rejected} 搏。分类需要连续上下文和后续心搏，${missing||"记录首尾可能无输出"}。两条路径按 ±50 ms 一对一关联。`:'合成信号不参与模型分类。';
  $('end').textContent=clock(sampleCount()/360);$('seek').max=sampleCount()-1;
  if(src&&data.kind==='mitdb_105'&&limit===3000){
    $('classes').append(' 原库前五分钟标注 417 搏，其中室性早搏 12 搏。课程模型仅统计已分类心搏，需逐搏核对。');
  }
  $('explain').innerHTML=`<b>如何理解本次结果</b><br>360 Hz · 0.5 Hz 高通 → 50 Hz 陷波 → 40 Hz 低通。独立纵轴按窗口缩放，数值为 ADC 计数，未经电极电压标定。<br>通过率按质量合格且完成预热的采样点数计算。心率按有效 RR 总时长加权，平滑曲线采用最近最多 5 个有效间期的中位数。信号不可用时停止统计。<br>${real?'CardioEdgeAI 的 N 类包含束支阻滞，不代表临床正常。S、V 结果需复核。':'合成信号的滤波曲线用于教学，检测采用项目原有模拟路径。'} RR 变化仅描述这一段记录，未确认正常搏，不能用来评定健康等级。`;
  active=marks[0]??beats.findIndex(p=>p.model);
  $('overview').open=marks.length>0;
  if(active<0&&beats.length)active=Math.min(3,beats.length-1);
  point=active>=0?beats[active].r:0;
  reportMode(false);
}
function drawReport(){
  if(!summary)return;
  if($('review-content').hidden){overview();return}
  inspect();
  const s=summary,rr=s.stats;
  const rates=s.peaks.map(p=>p.rr?[p.r/360,60000/p.rr]:null);
  const smooth=data.frames.slice(0,limit).map((f,i)=>f[1]==null?null:[i/10,f[1]]);
  chart('rate',[[blue,rates],[teal,smooth]],limit/10,t=>fix(t,0)+'s');
  $('variation').innerHTML=`<b style="color:${blue}">逐搏</b>　<b style="color:${teal}">平滑</b>　点击曲线定位心搏<br>平均 RR ${fix(rr.mean_ms)} ms · SDRR ${fix(rr.sdrr_ms)} ms<br>相邻 RR 差值均方根 ${fix(rr.rmssd_ms)} ms · ${rr.successive_pairs} 对`;
  const sp=s.spectrum;
  chart('power',sp?[[blue,sp.raw.map((v,i)=>[i/4,v])],[teal,sp.filtered.map((v,i)=>[i/4,v])]]:[],100,t=>t+'Hz');
  $('powerText').innerHTML=sp?`<b style="color:${blue}">原始</b>　<b style="color:${teal}">滤波后</b>　Welch 功率谱 · dB/Hz<br>49–51 Hz 频带功率变化 <b>${fix(sp.change,2)} dB</b><br>去掉预热 2 秒，4 秒窗，50% 重叠。`:'至少需要 6 秒记录才能计算完整的频谱窗口。';
}
let windowVersion=0;
async function showDecision(){
  const id=++windowVersion,beat=summary?.peaks[active];
  if(!$('decision').open)return;
  $('steps').hidden=true;
  if(!beat){$('algorithm').textContent='请选择带有 R 峰的区间。';return}
  const kind=data.kind;
  $('algorithm').textContent='正在复算检测窗口…';
  try{
    const w=await api(viewing?`record/${savedId}/window/${beat.r}`:`window/${kind}/${limit}/${beat.r}`);
    if(id!==windowVersion)return;
    const t=(beat.r-w.start)/360,end=(w.qrs.length-1)/360;
    const line=vs=>vs.map((v,i)=>[i/360,v]);
    const label=v=>fix(v+w.start/360,1)+'s';
    $('steps').hidden=false;
    $('algorithm').textContent=`第 ${active+1} 搏 · 确认窗口 ${label(0)} 至 ${label(end)}。带通后平方并进行约 80 ms 移动平均，红线为能量阈值 ${fix(w.threshold,0)}，橙线为局部搜索后确定的 R 峰位置。`;
    chart('qrs',[[blue,line(w.qrs)]],end,label,false,t);
    chart('energy',[[teal,line(w.energy)],[red,[[0,w.threshold],[end,w.threshold]]]],end,label,false,t);
  }catch(e){if(id===windowVersion)$('algorithm').textContent=e.message}
}
$('decision').ontoggle=showDecision;
let pendingFilters=false;
async function loadFilters(){
  const current=data;
  pendingFilters=true;
  try{
    const path=savedId?'record/'+savedId:'case/'+current.kind+'/'+current.ticks;
    const full=await api(path+'?compact=false');
    if(life.signal.aborted||data!==current)return;
    current.hp=full.hp;current.notch=full.notch;
  }catch{
    if(data===current){$('stage').value='filtered';notice('滤波阶段未载入，可重新选择。')}
  }finally{
    pendingFilters=false;
    if(!life.signal.aborted&&page==='study'&&data&&summary&&!$('review-content').hidden)inspect();
  }
}
function inspect(){
  showDecision();
  const peaks=summary.peaks,beat=peaks[active],stage=$('stage').value;
  const n=sampleCount(),size=Math.min(n,1800),start=clamp(point-Math.floor(size/2),0,n-size);
  $('seek').value=point;
  $('stageLabel').textContent=$('stage').selectedOptions[0].textContent+' · 检测路径 R 峰';
  drawWave('before',data.raw,start,start+size,[],blue);
  if(!data[stage]){
    $('stageLabel').textContent='正在载入滤波阶段…';
    surface('after');
    if(!pendingFilters)void loadFilters();
    return;
  }
  drawWave('after',data[stage],start,start+size,peaks,teal,beat?.r);
  drawTrack('qbar',data.frames.slice(0,limit),limit);
  const frame=data.frames[Math.min(limit-1,Math.floor(point/36))];
  $('loc').textContent=`${fix(point/360,2)} s · ${stateText[frame[0]]||'评估中'}　点击波形选择心搏，点击下方色带查看质量区间。`;
  $('prev').disabled=active<=0;$('next').disabled=active>=peaks.length-1;
  $('beatnum').textContent=beat?`第 ${active+1} / ${peaks.length} 搏`:'选中区间';
  const pair=(name,v)=>`<div class="row"><span>${name}</span><b>${v}</b></div>`;
  if(!beat){$('details').innerHTML='<p>此处未选中心搏。可点击 R 峰标记或切换到下一搏。</p>';return}
  const m=beat.model;
  $('details').innerHTML=pair('R 峰位置',fix(beat.r/360,3)+' s')+pair('RR 间期',fix(beat.rr,1)+' ms')+
    pair('逐搏心率',fix(60000/beat.rr,1)+' bpm')+(m?
    `<div class="big">${m.label} 类</div><p>模型输出分数 · 非诊断概率</p>`+
    ['N','S','V'].map(l=>pair(l,fix(m.scores[l],3))).join('')+
    `<p>模型定位 ${fix(m.r/360,3)} s · 信号等待 ${fix(m.latency,0)} ms</p>`:
    `<p>${measured(data)?(beat.reason||'未匹配到分类输出'):'合成数据不分类。'}</p>`);
}
function selectPoint(n,snap){
  point=clamp(Math.round(n),0,sampleCount()-1);
  let delta=Infinity;active=-1;
  summary.peaks.forEach((p,i)=>{const d=Math.abs(p.r-point);if(d<delta){delta=d;active=i}});
  if(delta>(snap?230:160))active=-1;
  if(snap&&active>=0)point=summary.peaks[active].r;
  inspect();
}
function moveBeat(dir){
  const i=active>=0?active+dir:summary.peaks.findIndex(p=>p.r>=point);
  if(summary.peaks[i])selectPoint(summary.peaks[i].r,true);
}
let historyRows=[];
function drawTrend(){
  const list=historyRows.slice(0,12).reverse();
  chart('trend',[[teal,list.map((r,i)=>r.rate==null?null:[i+1,r.rate])]],Math.max(1,list.length),t=>Number.isInteger(t)&&t>0?'#'+t:'',true);
}
async function history(){
  historyRows=await api('history');
  display('history');drawTrend();
  $('rows').innerHTML=historyRows.length?table(['保存时间','信号来源','时长','质量通过率','平均心率','操作'],
    historyRows.map((r,i)=>[new Date(r.stamp).toLocaleString('zh-CN',{hour12:false}),cases[r.kind],
      fix(r.ticks/10)+' 秒'+(r.ticks<r.planned?' · 提前结束':''),pct(r.quality),fix(r.rate)+' bpm',
      `<button data-open="${i}">查看报告</button><button data-delete="${i}">删除</button>`])):
    '<p>尚无回放记录。完成回放后将自动保存在本机。</p>';
}
async function bench(){
  const b=await api('benchmark'),s=b.scores,c=s.end_to_end,q=b.qrs.current.qrs_150ms;
  const acc=n=>fix(n*100,2)+'%';
  display('bench');
  $('evidence').innerHTML='<div class="summary">'+item('QRS 检测 F1',acc(q.f1),'',b.qrsN+' 条全长记录 · ±150 ms')+
    item('分类宏平均 F1',acc(c.macro_f1),'',b.clsN+' 条全长记录 · 实际链路')+item('分类目标覆盖率',acc(s.target_coverage),'','含未输出目标心搏')+
    item('S 类 F1',acc(c.f1[1]),'','该类别需要重点复核')+'</div>'+
    '<article class="card"><h2>QRS 检测对比</h2>'+table(['算法','正确检出','误检','漏检','F1 · ±150 ms','F1 · ±50 ms'],
    Object.entries(b.qrs).map(([k,v])=>[{current:'现有算法 + 质量检查',xqrs:'XQRS',fastnvg:'FastNVG'}[k]||k,v.qrs_150ms.tp,v.qrs_150ms.fp,v.qrs_150ms.fn,acc(v.qrs_150ms.f1),acc(v.qrs_50ms.f1)]))+
    '<p>现有算法分块处理，另两种方法整段输入。三条路径的预处理和质量筛选不同。</p></article>'+
    '<article class="card"><h2>心搏分类 · 端到端混淆矩阵</h2>'+table(['参考类别','预测 N','预测 S','预测 V','未输出','召回率','F1'],
    s.labels.map((l,i)=>[l,...s.confusion[i],s.unclassified_target_beats[i],acc(c.recall[i]),acc(c.f1[i])]))+
    '<p>行表示参考标注，列表示模型输出。以 ±150 ms 一对一匹配，F1 统计还计入未匹配及范围外的预测。公开数据评估不代表本机实采记录的准确率。</p></article>'+
    '<article class="card"><details><summary>早期短片段评测 · 10 条 × 5 分钟 · F1 '+acc(b.pilot.f1)+'</summary>'+
    table(['记录','正确检出','误检','漏检','F1'],b.pilotRows.map(([r,v])=>[r,v.tp,v.fp,v.fn,acc(v.f1)]))+
    '<p>这组短片段中的 50 次误检均来自 207 号记录。与上方全长评测分别统计。</p></details></article>';
}
async function go(name){
  if(name==='history')return history();
  if(name==='bench')return bench();
  if(name==='study'&&summary){openReport();return}
  display('watch');
  if(!data||data.ticks!==planned||data.kind!==mode||saved||!preview)await loadCase();
  else drawWatch();
}
$('rows').onclick=e=>task(async()=>{
  const el=e.target.dataset;
  if(el.delete!==undefined){
    const r=historyRows[+el.delete];
    if(confirm('仅删除本机这条回放记录？原始文件将保留。')){
      await api('history/'+r.id,'DELETE');
      if(playingId===r.id){saved=false;playingId=crypto.randomUUID()}
      await history();
    }
  }else if(el.open!==undefined){
    const r=historyRows[+el.open];
    const d=await api(`case/${r.kind}/${r.ticks}?fingerprint=${r.fingerprint}`);
    data=summary=d;planned=r.planned;mode=r.kind;$('kind').value=mode;
    playingId=r.id;saved=true;stamp=new Date(r.stamp).toLocaleString('zh-CN',{hour12:false});preview=false;openReport();
  }
});
$('nav').onclick=e=>{if(e.target.dataset.page)task(()=>go(e.target.dataset.page))};
$('kind').onchange=()=>task(loadCase);
$('duration').onclick=e=>{if(e.target.dataset.min)task(()=>{planned=Number(e.target.dataset.min)*600;return loadCase()})};
$('play').onclick=play;
$('example').onclick=()=>task(()=>{savedId=null;summary=data;playingId=crypto.randomUUID();saved=false;preview=true;stamp='';openReport()});
$('save').onclick=()=>task(saveReport);
$('back').onclick=$('again').onclick=()=>viewing?bridge.exit(savedId):task(()=>go('watch'));
let restoreFold=false;
window.addEventListener('beforeprint',()=>{
  if(page!=='study'||$('overview').hidden||$('overview').open)return;
  restoreFold=true;
  $('overview').open=true;
  overview();
},{signal:life.signal});
window.addEventListener('afterprint',()=>{
  if(restoreFold)$('overview').open=false;
  restoreFold=false;
},{signal:life.signal});
$('print').onclick=()=>window.print();
$('full').onclick=async()=>{try{await(document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen())}catch{notice('请使用 F11 切换全屏。')}};
document.addEventListener('fullscreenchange',()=>{$('full').textContent=document.fullscreenElement?'退出全屏':'全屏'},{signal:life.signal});
function setExpert(on){
  expert=on;
  $('watch').classList.toggle('simple',!on);
  $('rawPanel').hidden=!on;
  $('clean').style.height=on?'':bridge?.paired?'24vh':'36vh';
  $('expert').textContent=on?'简洁视图':'专业视图';
  $('expert').setAttribute('aria-pressed',String(on));
  drawWatch();
}
$('expert').onclick=()=>setExpert(!expert);
setExpert(!bridge);
$('scale').onchange=$('showR').onchange=drawWatch;
$('stage').onchange=inspect;
$('seek').oninput=e=>selectPoint(+e.target.value,false);
$('prev').onclick=()=>moveBeat(-1);$('next').onclick=()=>moveBeat(1);
$('qbar').onclick=e=>selectPoint(pointer(e)*sampleCount(),false);
$('rate').onclick=e=>selectPoint(pointer(e,39,13)*sampleCount(),true);
$('before').onclick=$('after').onclick=e=>{
  const n=sampleCount(),size=Math.min(n,1800);
  selectPoint(clamp(point-Math.floor(size/2),0,n-size)+pointer(e,41,12)*size,true);
};
function redraw(){
  if(page==='watch')drawWatch();
  if(page==='study')drawReport();
  if(page==='history')drawTrend();
}
for(const event of ['resize','beforeprint','afterprint'])window.addEventListener(event,redraw,{signal:life.signal});
async function monitorMeasurement(taskInfo){
  const {id,simulation,duration_s}=taskInfo;
  const alive=()=>!life.signal.aborted;
  planned=duration_s*10;mode=simulation;preview=false;
  $('total').textContent=clock(duration_s);
  $('watch').querySelector('.setup label').hidden=true;
  $('duration').hidden=$('example').hidden=$('nav').hidden=true;
  $('save').hidden=$('back').hidden=true;
  $('caseHint').textContent=(mode==='flat'?'平直干扰实验':'合成心电')+' · '+duration_s/60+' 分钟 · 服务端计时';
  $('origin').textContent='模拟终端';
  $('play').classList.remove('stop');
  $('play').disabled=true;
  $('play').textContent='正在准备…';
  $('caseHint').textContent=(mode==='flat'?'平直干扰':'模拟信号')+' · '+duration_s/60+' 分钟';
  $('badge').textContent='正在连接';
  $('advice').textContent='正在等待终端信号。离开页面不会中断任务。';
  let stopping=false,finished=false,painted=0,serverTick=0,received=0;
  let retryStop=false;
  $('play').onclick=async()=>{
    if(stopping||finished||!alive()||serverTick<1)return;
    retryStop=false;
    stopping=true;$('play').disabled=true;$('play').textContent='正在结束…';
    try{await bridge.stop(id)}
    catch(e){
      if(!alive()||finished)return;
      stopping=false;
      retryStop=!e.status||e.status>=500;
      $('play').disabled=retryStop;
      $('play').textContent=retryStop?'等待重连…':'重试结束';
      notice(retryStop?'结束请求尚未确认。请保持页面打开，重连后会重试，时长以终端为准。':e.message);
    }
  };
  function paint(now){
    if(!alive()||finished)return;
    if(now-painted>=40&&data&&received){
      const since=Math.min(1200,Math.max(0,performance.now()-received));
      tick=clamp(serverTick+Math.floor(since/100),1,planned);
      startTime=performance.now()-Math.min(planned*100,serverTick*100+since);
      running=true;drawWatch();painted=now;
      if(performance.now()-received>2500)$('badge').textContent='等待重新同步';
    }
    requestAnimationFrame(paint);
  }
  requestAnimationFrame(paint);
  let timer;
  life.signal.addEventListener('abort',()=>clearTimeout(timer),{once:true});
  async function poll(){
    try{
      const info=await api('live/'+id);
      if(!alive())return;
      notice();
      if(info.status==='completed'){
        savedId=info.session_id;
        const record=await api('record/'+savedId);
        if(!alive())return;
        finished=true;running=false;viewing=true;saved=true;
        data=summary=record;stamp=new Date(record.stamp).toLocaleString('zh-CN',{hour12:false});
        openReport();return;
      }
      if(['failed','expired'].includes(info.status)){
        finished=true;running=false;$('play').disabled=true;$('play').textContent='任务已结束';
        $('badge').textContent='已结束';$('advice').textContent=info.message;
        $('play').textContent='返回记录';$('play').disabled=false;$('play').classList.remove('stop');
        $('play').onclick=()=>bridge.exit();notice();return;
      }
      if(retryStop&&!info.stopping&&info.status==='recording')void $('play').onclick();
      if(info.stopping||info.status==='uploading'){
        retryStop=false;stopping=true;$('play').disabled=true;$('play').textContent='正在保存…';
      }
      if(info.status==='recording'&&!data){
        data=await api('case/'+mode+'/'+planned);
        if(!alive())return;
        return void (timer=setTimeout(poll,0));
      }
      if(data){
        serverTick=info.ticks;received=performance.now();
        if(serverTick>0&&!stopping&&!retryStop){
          $('play').classList.add('stop');$('play').disabled=false;$('play').textContent='提前结束';
        }
      }
      else $('advice').textContent=info.message;
    }catch(e){
      if(!alive())return;
      notice(retryStop?'结束请求尚未确认。请保持页面打开，重连后会重试，时长以终端为准。':'同步暂时中断，正在重新连接。'+e.message);
      if(e.status===404||e.status===403){finished=true;running=false;notice('任务已失效，请返回记录查看。');return}
    }
    if(alive())timer=setTimeout(poll,850);
  }
  await poll();
}
if(bridge?.live)monitorMeasurement(bridge.live);
else task(async()=>{
  if(viewing){
    notice('正在读取记录并复算心搏与质量…');
    $('advice').textContent='从我的记录读取数据，正在复算心搏与质量。';
    data=summary=await api('record/'+savedId);
    notice();planned=data.planned;mode=data.kind;stamp=new Date(data.stamp).toLocaleString('zh-CN',{hour12:false});
    saved=true;preview=false;openReport();return;
  }
  if(bridge?.bench)return bench();
  const options=await api('options');
  cases=options.cases;
  for(const key of options.public_cases||[])publicKinds.add(key);
  $('kind').innerHTML=Object.entries(cases).filter(([k])=>options.real||k!=='real').map(([k,v])=>`<option value="${k}">${v}</option>`).join('');
  if(!options.real)$('kind').value='sim';
  if(bridge?.publicExample){
    if(!publicKinds.has(bridge.publicExample))throw Error('该公开示例暂不可用');
    $('kind').value=bridge.publicExample;
    planned=3000;
    notice('正在生成公开回放报告，首次分析需要一点时间…');
    await loadCase();
    if(life.signal.aborted)return;
    if(!data.public_source||data.kind!==bridge.publicExample)throw Error('公开示例来源不匹配');
    notice();
    openReport();
    return;
  }
  if(!bridge&&publicKinds.has('afdb')){
    $('kind').value='afdb';planned=600;
  }
  await loadCase();
});
return ()=>{running=false;clearTimeout(deadlineTimer);life.abort();$('ai-confirm')?.close?.()};
}
