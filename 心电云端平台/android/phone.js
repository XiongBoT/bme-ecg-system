import {bindPlots} from '/studio-assets/plots.js';
import {unlock,profileStorage,summary,lifeRequest,dateOf,formatRate} from './phone-store.mjs';

const $=id=>document.getElementById(id);
const {drawWave,drawTrack,teal,clock,stateText}=bindPlots($);
const shadow=$('life-host').attachShadow({mode:'open'});
const screen=$('screen'),drawer=$('personal');
let vault,catalog,life,mounting,tab='home',route='',run=null,version=0,current=null;
function tag(parent,type,text='',cls=''){
  const el=document.createElement(type);
  el.textContent=text;el.className=cls;parent.append(el);return el;
}
function button(parent,label,fn,cls=''){
  const b=tag(parent,'button',label,cls);
  b.onclick=fn;
  return b;
}
async function asset(name){
  const res=await fetch('/phone/'+name+'.json');
  if(!res.ok)throw Error('无法读取本机资源');
  return res.json();
}
function problem(){ $('notice').textContent='操作未完成，请检查本机空间并重试。' }
window.addEventListener('unhandledrejection',problem);
function select(name){
  drawer.close();
  version++;tab=name;current=null;
  $('notice').textContent='';
  const lifePage=['journal','plans','weekly-report'].includes(name);
  $('home').hidden=name!=='home';
  $('life').hidden=!lifePage;
  screen.hidden=lifePage||name==='home';
  screen.replaceChildren();
  for(const b of document.querySelectorAll('[data-tab]')){
    if(b.dataset.tab===(name==='weekly-report'?'journal':name==='report'?'home':name))b.setAttribute('aria-current','page');
    else b.removeAttribute('aria-current');
  }
  window.scrollTo(0,0);
}
function detail(title,back=home){
  select('detail');
  current=back;
  tag(screen,'h1',title);
}
function navigate(_,path,date){
  if(_==='records'){home(date);return}
  route=path;
  select(path.slice(1).split('?')[0]);
}
async function openLife(path){
  if(mounting)return;
  mounting=true;
  try{await showLife(path)}
  finally{mounting=false}
}
async function showLife(path){
  drawer.close();
  if(!life){
    const id=++version;
    await import('/life-assets/app.js');
    if(id!==version)return;
    for(const href of ['/life-assets/app.css','/assets/unified.css']){
      const css=tag(shadow,'link');css.rel='stylesheet';css.href=href;
    }
    const host=tag(shadow,'div','','hl-shell');
    try{life=await window.healthShell.mount(host,'',path)}
    catch(e){shadow.replaceChildren();throw e}
  }else if(route!==path)await life.open(path);
  navigate('',path);
}
function menu(){if(!run&&vault&&!shadow.querySelector('dialog[open],.hl-dialog-content'))drawer.showModal()}
$('unlock').onsubmit=async e=>{
  e.preventDefault();
  const name=$('name').value.trim(),create=e.submitter===$('create');
  $('login').disabled=$('create').disabled=true;
  $('error').textContent='';
  try{
    catalog=await asset('index');
    vault=await unlock(profileStorage(),name,$('password').value,create);
    $('password').value='';
    $('profile').textContent=name;
    $('avatar').textContent=Array.from(name)[0];
    $('unlock').hidden=true;
    $('app-phone').hidden=false;
    window.healthShell={request:lifeRequest(vault,name),navigate,phone:true};
    home();
  }catch(e){
    $('error').textContent=e.name==='OperationError'?'密码不正确或本机档案损坏':e.name==='QuotaExceededError'?'本机空间不足':e.message;
  }finally{$('login').disabled=$('create').disabled=false}
};
function list(dst,items,trash=false){
  dst.replaceChildren();
  if(!items.length){
    tag(dst,'p',trash?'回收站为空':'暂无记录');
    if(!trash&&!$('reset').hidden)return;
    if(!trash&&dst===$('records')){
      const card=tag(dst,'div','','card');
      tag(card,'h3','从一段公开心电开始');
      tag(card,'p','可以先查看公开波形和报告，或发起模拟测量，体验提前结束和保存记录。');
      button(card,'查看首分钟报告',()=>showReport({kind:'afdb',ticks:600}),'link');
    }
  }
  for(const item of items){
    const b=button(dst,catalog.labels[item.kind]+' · '+item.ticks/10+' 秒',()=>trash?restore(item):showReport(item),'card');
    tag(b,'small',new Date(item.stamp).toLocaleString()+(trash?' · 恢复或清理':' · 查看报告 ›'));
  }
}
function home(day){
  select('home');
  const date=typeof day==='string'?day:'';
  $('list-title').textContent=date?date+' 记录':'最近记录';
  $('reset').hidden=!date;
  list($('records'),vault.state.records.filter(r=>!r.trash&&(!date||r.day===date)));
}
function trash(){
  detail('回收站');
  list(tag(screen,'div'),vault.state.records.filter(r=>r.trash),true);
}
async function modify(item,mode){
  await vault.change(s=>{
    if(mode==='erase')s.records=s.records.filter(r=>r.id!==item.id);
    else s.records.find(r=>r.id===item.id).trash=mode==='trash';
  });
  if(mode==='erase')trash();else home();
}
function restore(item){
  detail('已删除的模拟记录',trash);
  tag(screen,'p',new Date(item.stamp).toLocaleString()+' · '+item.ticks/10+' 秒');
  button(screen,'恢复记录',()=>modify(item,'restore'),'primary');
  button(screen,'永久删除',()=>{if(confirm('永久删除这条记录？此操作无法撤销。'))modify(item,'erase')},'link');
}
function trends(){
  detail('模拟趋势');
  const choices=tag(screen,'div','','row'),rows=tag(screen,'div');
  for(const [label,len] of [['日',10],['月',7],['年',4]]){
    button(choices,label,()=>{
      rows.replaceChildren();
      for(const b of choices.children)b.classList.toggle('primary',b.textContent===label);
      const groups=new Map();
      for(const r of vault.state.records.filter(r=>!r.trash)){
        const key=r.day.slice(0,len);
        if(!groups.has(key))groups.set(key,[]);
        groups.get(key).push(r);
      }
      if(!groups.size)tag(rows,'p','暂无模拟记录');
      for(const [key,items] of groups){
        const rates=items.map(r=>r.rate).filter(Number.isFinite);
        const avg=formatRate(rates.length?rates.reduce((a,b)=>a+b,0)/rates.length:null);
        const section=tag(rows,'details','','card');
        tag(section,'summary',key+' · '+items.length+' 次 · 均值 '+avg);
        list(tag(section,'div'),items);
      }
    });
  }
  tag(screen,'small','按记录平均心率汇总，未获得心率的片段不参与均值。');
  choices.firstChild.click();
}
function choices(parent,options){
  const el=tag(parent,'select');
  for(const [value,label] of options)el.add(new Option(label,value));
  return el;
}
function replay(previous){
  detail('公开心电回放');
  const card=tag(screen,'div','','card');
  const kind=choices(tag(card,'label','PhysioNet · ' + (Object.keys(catalog.labels).length-2) + ' 条公开记录'),Object.entries(catalog.labels).filter(([k])=>!['sim','flat'].includes(k)));
  const length=choices(tag(card,'label','时长'),[[600,'1 分钟'],[1800,'3 分钟'],[3000,'5 分钟']]);
  if(previous){
    kind.value=previous.kind;
    // An early stop changes the report length, not the user's replay setting.
    length.value=String(previous.planned??previous.ticks);
  }
  const actions=tag(card,'div','','row');
  button(actions,'开始回放',()=>begin(kind.value,+length.value),'primary');
  button(actions,'查看报告',()=>showReport({kind:kind.value,ticks:+length.value}));
  tag(card,'p','库名表示来源。公开回放不写入个人历史、趋势或周报。');
  const credit=tag(screen,'details','','card');
  tag(credit,'summary','数据来源与许可');
  for(const line of catalog.credits.split('\n').filter(Boolean))tag(credit,'p',line);
}
function canvas(parent){
  tag(parent,'canvas').id='trace';
  tag(parent,'canvas').id='track';
}
function paint(clip,tick){
  const end=tick*36;
  drawWave('trace',clip.wave,Math.max(0,end-1440),end,clip.peaks.filter(p=>p.seen<=end),teal);
}
function busy(value){
  for(const b of document.querySelectorAll('nav button,header button'))b.disabled=value;
}
async function begin(kind,planned){
  $('setup').close();
  select('live');busy(true);
  const id=version;
  tag(screen,'h1',catalog.labels[kind]);
  const card=tag(screen,'div','','card'),info=tag(card,'strong','准备波形…');
  canvas(card);
  const status=tag(card,'p');
  try{
    const clip=await asset(kind);
    if(version!==id)return;
    const stamp=Date.now();
    run={kind,planned,stamp,clip,id:crypto.randomUUID(),ticks:1};
    button(card,clip.source?'结束并查看':'结束并保存',finish,'primary').id='stop';
    const step=()=>{
      if(!run||run.saving)return;
      const ticks=run.ticks=Math.min(planned,Math.max(1,Math.floor((Date.now()-stamp)/100)));
      const frame=clip.frames[ticks-1];
      info.textContent=clock(Math.floor(ticks/10))+' / '+clock(planned/10)+' · '+formatRate(frame[1]);
      status.textContent=(stateText[frame[0]]||'分析中')+' · '+(clip.source?'公开回放':'模拟信号');
      paint(clip,ticks);
      drawTrack('track',clip.frames.slice(0,planned),ticks);
      if(ticks>=planned)void finish();else run.timer=setTimeout(step,100);
    };
    step();
  }catch{run=null;busy(false);home();problem()}
}
async function finish(){
  if(!run||run.saving)return;
  run.saving=true;clearTimeout(run.timer);
  const {id,kind,ticks,planned,stamp,clip}=run;
  const item={id,kind,ticks,planned,stamp,day:dateOf(new Date(stamp)),rate:summary(clip,ticks).rate,fingerprint:clip.fingerprint};
  try{
    if(!clip.source)await vault.change(s=>{if(!s.records.some(r=>r.id===id))s.records.unshift(item)});
  }catch{
    run.saving=false;problem();$('stop').textContent='重试保存';return;
  }
  run=null;busy(false);
  await showReport(item,clip);
}
async function showReport(item,clip){
  select('report');
  const id=version;
  const {kind,ticks}=item;
  clip=clip||await asset(kind);
  if(id!==version)return;
  if(item.fingerprint&&clip.fingerprint!==item.fingerprint){
    tag(screen,'p','波形版本已变化，无法还原原报告。');return;
  }
  const src=clip.source,m=summary(clip,ticks);
  current=src?()=>replay(item):home;
  tag(screen,'h1',catalog.labels[kind]+' · 报告');
  const card=tag(screen,'div','','card');
  if(!src)button(card,'当天日记',()=>openLife('/journal?date='+item.day),'diary-action');
  tag(card,'small',(src?'公开回放':'模拟测量')+' · '+m.seconds+' 秒'+(ticks<item.planned?' · 提前结束':''));
  const grid=tag(card,'div','','grid');
  for(const [label,value] of [['平均心率',formatRate(m.rate)],['有效时长',m.usable.toFixed(1)+' 秒'],['质量通过率',m.quality.toFixed(1)+'%'],['R 峰',m.count+' 个']])
    tag(tag(grid,'div',label),'strong',value);
  canvas(card);
  drawTrack('track',clip.frames.slice(0,ticks),ticks);
  const seek=tag(card,'input');
  seek.type='range';seek.min=Math.min(40,ticks);seek.max=ticks;seek.value=ticks;
  seek.setAttribute('aria-label','浏览波形');seek.oninput=()=>paint(clip,+seek.value);seek.oninput();
  const insight=tag(card,'details');tag(insight,'summary','本地解读');
  tag(insight,'p',m.usable<10||m.quality<80||!m.rate?'有效信息有限，请先查看质量色带，再选择稳定片段。':'平均值来自有效心搏间期。拖动波形下方的滑块，可以核对心搏位置和质量色带。');
  if(src){
    tag(card,'p','逐搏分类 · '+Object.entries(m.classes).map(([k,v])=>k+' '+v).join('　'));
    tag(card,'small',src.source+' · '+src.record+' · '+src.channel+' · '+src.hz+' → 360 Hz · '+src.license);
    for(const [a,b] of src.afib)if(a<m.seconds)tag(card,'p','原库 AFIB 标注 '+a+' – '+Math.min(b,m.seconds)+' 秒');
  }else{
    button(card,'移入回收站',()=>modify(item,'trash'),'link');
  }
  tag(screen,'small','课程算法回放，仅供学习。模拟和公开数据均不反映个人健康。');
}
// Keep unsaved text only in the current unlocked page. Locking reloads it.
let noteDraft='',writingNote=false;
function discover(){
  select('discover');
  const switches=tag(screen,'div','','row'),body=tag(screen,'div');
  function render(topic){
    body.replaceChildren();
    for(const b of switches.children)b.classList.toggle('primary',b.textContent===topic);
    if(topic==='百科'){
      const search=tag(body,'input');search.type='search';search.placeholder='搜索百科';search.setAttribute('aria-label','搜索百科');
      const results=tag(body,'section');
      results.setAttribute('aria-live','polite');
      search.oninput=()=>{
        results.replaceChildren();
        const query=search.value.trim().toLowerCase();
        for(const [label,[org,url],entries] of catalog.articles){
          const matches=entries.filter(e=>(label+e.join('')).toLowerCase().includes(query));
          if(!matches.length)continue;
          const group=tag(results,'details','','card');
          tag(group,'summary',label+' · '+matches.length);group.open=!!query;
          for(const [title,intro,exercise] of matches){
            const part=tag(group,'details');tag(part,'summary',title);
            tag(part,'p',intro);tag(part,'p',exercise);tag(part,'small',org+' · '+url);
          }
        }
        if(!results.childElementCount)tag(results,'p','未找到相关内容，请换个关键词。');
      };
      search.oninput();
    }else{
      tag(body,'p','本机交流笔记仅自己可见，不会自动发布。');
      const input=tag(body,'textarea');input.placeholder='写下今天的观察';input.maxLength=1000;
      input.value=noteDraft;
      const feedback=tag(body,'div');
      feedback.setAttribute('role','status');
      input.oninput=()=>{noteDraft=input.value;feedback.textContent=''};
      async function changeNote(change,savedDraft){
        if(writingNote)return;
        writingNote=true;
        try{
          await vault.change(change);
          if(noteDraft===savedDraft)noteDraft='';
          $('notice').textContent='';
        }catch{
          problem();return;
        }finally{writingNote=false}
        if(input.isConnected)render(topic);
      }
      button(body,'保存笔记',()=>{
        const draft=input.value;
        if(!draft.trim()){
          feedback.textContent='请先填写笔记内容。';
          input.focus();return;
        }
        return changeNote(s=>s.posts.unshift(draft.trim()),draft);
      },'primary');
      for(const [i,text] of vault.state.posts.entries()){
        const card=tag(body,'div','','card');tag(card,'p',text);
        button(card,'删除',()=>{if(confirm('删除这条笔记？'))return changeNote(s=>s.posts.splice(i,1))},'link');
      }
      for(const [label,,entries] of catalog.articles){
        const card=tag(body,'details','','card');tag(card,'summary','讨论 · '+label);
        for(const [title,summary,exercise] of entries.slice(0,6)){
          tag(card,'h3',title);tag(card,'p',summary);tag(card,'p',exercise);
        }
      }
    }
  }
  for(const name of ['百科','交流笔记'])button(switches,name,()=>render(name));
  render('百科');
}
$('avatar').onclick=$('mine').onclick=menu;
drawer.querySelector('button').onclick=()=>drawer.close();
$('measure').onclick=()=>$('setup').showModal();
$('cancel').onclick=()=>$('setup').close();
$('start').onclick=()=>begin($('signal').value,+$('duration').value);
$('trend').onclick=trends;$('reset').onclick=home;$('replay').onclick=()=>replay();
$('weekly').onclick=()=>openLife('/weekly-report');
$('lock').onclick=()=>location.reload();
$('recycle').onclick=trash;
for(const b of document.querySelectorAll('[data-tab]')){
  const key=b.dataset.tab;
  b.onclick=()=>key==='home'?home():key==='discover'?discover():openLife('/'+key);
}
let swipe;
document.addEventListener('touchstart',e=>{
  const p=e.touches[0];
  swipe=e.touches.length===1&&(drawer.open||p.clientX<32)&&!e.target.closest('input,select,textarea,canvas')?p:null;
},{passive:true});
document.addEventListener('touchend',e=>{
  if(!swipe)return;
  const p=e.changedTouches[0],dx=p.clientX-swipe.clientX,dy=p.clientY-swipe.clientY;swipe=null;
  if(Math.abs(dx)<Math.max(56,Math.abs(dy)*1.8))return;
  if(drawer.open&&dx<0)drawer.close();else if(dx>0&&!document.querySelector('dialog[open]'))menu();
},{passive:true});
window.phoneBusy=()=>!!run||mounting||tab==='live';
window.ecgLinkedBack=()=>{
  const dialog=document.querySelector('dialog[open]')||shadow.querySelector('dialog[open]');
  if(dialog){dialog.close();return true}
  const close=shadow.querySelector('.hl-dialog-close');
  if(close){close.click();return true}
  if(run||mounting||tab==='live')return 'busy';
  if(!vault||tab==='home')return false;
  if(tab==='weekly-report')void openLife('/journal');else (current||home)();
  return true;
};
