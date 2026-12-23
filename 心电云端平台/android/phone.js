import {renderScreening} from '/studio-assets/screening.js';
import {bindPlots} from '/studio-assets/plots.js';
import {unlock,profileStorage,summary,lifeRequest,dateOf,formatRate,phoneSync,phoneReplica} from './phone-store.mjs';

const $=id=>document.getElementById(id);
const {drawWave,drawTrack,teal,clock,stateText}=bindPlots($);
const shadow=$('life-host').attachShadow({mode:'open'});
const screen=$('screen'),drawer=$('personal');
const overview=ECGHealth.overview($('home'),()=>openLife('/plans'));
$('home').querySelector('.intro').after(overview.box);
let selectedDay='';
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
  $('more').open=false;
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
let port,sync,sequence=0,verified,retry,needInbox=false,stageFailed=false,backgroundBusy=false;
const waiters=new Map();
window.addEventListener('message',event=>{
  if(event.data!=='phone-sync'||port||!event.ports[0])return;
  port=event.ports[0];
  port.onmessage=({data})=>{
    const result=JSON.parse(data);
    waiters.get(result.id)?.(result);
  };
  schedule();
});
function cloud(payload){
  return new Promise((resolve,reject)=>{
    if(!port)return reject(Error('连接未就绪'));
    const id=++sequence;
    const timer=setTimeout(()=>waiters.get(id)?.({status:503}),60000);
    waiters.set(id,result=>{
      clearTimeout(timer);waiters.delete(id);
      if(result.status)reject(Object.assign(Error('无法同步'),{status:result.status}));
      else resolve(result);
    });
    port.postMessage(JSON.stringify({...payload,id}));
  });
}
function syncView(message=''){
  const account=vault.state.sync,count=sync.pending(),active=account?.active;
  const badge=!account?'仅本机':!active?'已暂停':count?'待处理 '+count:
    account.twoWay&&!account.last?'待同步':message?'同步待确认':'已同步';
  $('badge').textContent=badge;
  $('brief').textContent=account?account.username+' · '+badge:'未开启自动同步';
  $('progress').textContent=message||(stageFailed?'后台任务更新失败，请重试。':$('brief').textContent+
    (account?.twoWay?' · 双向同步'+(account.last?' · 上次联网 '+new Date(account.last).toLocaleString():''):account?' · 仅补传':''));
  $('upgrade').hidden=!active||account.twoWay;
  $('background').hidden=$('background-note').hidden=!active||!account.twoWay;
  $('background').textContent=account?.background?'暂停后台同步':'开启后台同步';
  $('background').disabled=backgroundBusy;
  $('pause').hidden=!active;
  $('check').textContent=active?'立即重试':'核对云端账号';
  const rows=sync.conflicts();
  if(account?.twoWay){
    const root=$('conflicts');
    root.replaceChildren();
    for(const {key,item,cloud:other} of rows){
      tag(root,'strong',(item.day||item.title||new Date(item.stamp).toLocaleString())+' · 两端内容不同');
      for(const [side,name,data] of [['local','本机',item],['cloud','云端',other]]){
        tag(root,'p',name+' · '+describe(data));
        button(root,'采用'+name,async()=>{
          if(!confirm('采用'+name+'这一版同步到两端？另一版的修改将被替换。'))return;
          try{
            await sync.resolve(key,side,other);
            window.dispatchEvent(new Event('replica-updated'));
            await transfer();
          }catch{syncView('内容已变更，请重新同步后再选择。')}
        });
      }
    }
    return;
  }
  $('conflicts').textContent=rows.length?'内容不一致或无法写入，已保留两端数据。请在云端核对以下条目。'+
    rows.slice(0,4).map(({item})=>item.day||item.title||new Date(item.stamp).toLocaleString()).join('、'):'';
}
function describe(item){
  if(item.type==='plan')return [item.title,item.active?'启用':'暂停','周'+item.weekdays.join('、'),
    item.reminder_enabled?item.reminder_time:'无提醒','打卡 '+item.checks.join('、')].join(' · ');
  const status=item.trash?'回收站':'已保存';
  if(!item.entry)return status+' · '+item.ticks/10+' 秒';
  const e=item.entry;
  return [status,'睡眠 '+(e.sleep_minutes??'—')+' 分钟','活动 '+(e.activity_minutes??'—')+' 分钟',
    e.mood,...e.symptom_tags,e.note].filter(Boolean).join(' · ');
}
function schedule(){
  clearTimeout(retry);
  if(!sync||!vault.state.sync?.active)return;
  retry=setTimeout(transfer,850);
}
const feedback=status=>status===507?'无法保存同步进度，请检查手机可用空间后重试。':
  status===401?'请登录原云端账号，返回后重试。':
  status===403?'账号或生活档案已切换，已停止上传。请登录原账号。':
  status===409?'记录版本已变化，将重新核对两端。':
  status===422?'部分记录未通过校验，请核对日期和记录内容。其他记录仍会同步。':
  status===404?'云端服务尚未升级，记录保留在手机。':'暂时无法连接，记录已保留，联网后自动重试。';
async function stage(){
  if(!vault.state.sync?.background||backgroundBusy)return;
  try{await cloud({...sync.background(),action:'stage'});stageFailed=false}
  catch{stageFailed=true}
}
function scope(){
  const {owner,profile,slot}=vault.state.sync;
  return {owner,profile,slot};
}
async function background(enable){
  if(backgroundBusy)return false;
  backgroundBusy=true;syncView();
  try{
    if(!enable)await cloud({...scope(),action:'cancel'});
    await vault.change(s=>{s.sync.background=enable},false);
    needInbox=false;
    if(enable)await cloud({...sync.background(),action:'background'});
    stageFailed=false;
    return true;
  }catch{
    if(enable){
      await cloud({...scope(),action:'cancel'}).catch(()=>{});
      await vault.change(s=>{s.sync.background=false},false);
    }
    stageFailed=true;
    return false;
  }finally{backgroundBusy=false;syncView()}
}
$('background').onclick=async()=>{
  const on=vault.state.sync.background;
  if(!on&&!confirm('授权安卓在应用关闭后同步当前档案的加密副本？可随时在这里暂停。'))return;
  if(await background(!on))schedule();
};
async function transfer(){
  clearTimeout(retry);
  if(!sync||!vault.state.sync?.active||document.hidden)return;
  const two=vault.state.sync.twoWay;
  if(!two&&sync.pending()===sync.conflicts().length){syncView();return}
  syncView(two?'正在双向同步…':'正在补传…');
  if(needInbox&&port){
    needInbox=false;
    try{
      const {cache}=await cloud({...scope(),action:'inbox'});
      if(cache)await sync.flush(cache);
    }catch(e){
      if(e.status===410)await vault.change(s=>{s.sync.background=false},false);
      stageFailed=true;
    }
  }
  const status=await sync.flush();
  if(!status&&two)await stage();
  syncView(status?feedback(status):'');
  if(!status&&two&&vault.state.sync.active)retry=setTimeout(transfer,30000);
  if(!status&&sync.pending()>sync.conflicts().length)schedule();
  if(status&&vault.state.sync?.active){
    clearTimeout(retry);
    retry=setTimeout(transfer,status===401||status===403?60000:15000);
  }
}
window.addEventListener('online',schedule);
document.addEventListener('visibilitychange',()=>{
  if(!document.hidden){
    needInbox=!!vault?.state.sync?.background;
    schedule();
  }
});
$('sync').onclick=()=>{drawer.close();syncView();$('panel').showModal()};
$('dismiss').onclick=()=>$('panel').close();
$('panel').onclose=()=>{verified=null;$('approve').hidden=true};
$('sign-in').onclick=()=>{
  verified=null;$('approve').hidden=true;
  port?.postMessage(JSON.stringify({id:++sequence,action:'login'}));
};
$('check').onclick=()=>vault.state.sync?.active?transfer():verify();
$('upgrade').onclick=verify;
async function verify(){
  $('check').disabled=true;$('approve').hidden=true;syncView('正在核对云端登录…');
  try{
    verified=await cloud({action:'account'});
    if(!$('panel').open)return;
    const prior=vault.state.sync;
    if(prior&&(prior.owner!==verified.owner||prior.profile!==verified.profile))return syncView(feedback(403));
    syncView('本机「'+$('profile').textContent+'」将绑定云端「'+verified.username+'」。仅限本人，绑定后不可换绑到他人。');
    $('approve').textContent='确认双向同步 · '+verified.username;
    $('approve').hidden=false;
  }catch(e){syncView(feedback(e.status))}
  finally{$('check').disabled=false}
};
$('approve').onclick=async()=>{
  $('approve').hidden=true;
  const account=verified;verified=null;
  if(!account)return;
  if(vault.state.sync?.active)await sync.pause();
  const next=phoneReplica(vault,cloud);
  await next.enable(account);sync=next;syncView();await transfer();
};
$('pause').onclick=async()=>{
  if(backgroundBusy||vault.state.sync.background&&!await background(false))return;
  await sync.pause();clearTimeout(retry);syncView();
};
$('unlock').onsubmit=async e=>{
  e.preventDefault();
  const name=$('name').value.trim(),create=e.submitter===$('create');
  $('login').disabled=$('create').disabled=true;
  $('error').textContent='';
  try{
    catalog=await asset('index');
    vault=await unlock(profileStorage(),name,$('password').value,create);
    sync=vault.state.sync?.twoWay?phoneReplica(vault,cloud):phoneSync(vault,cloud);
    needInbox=!!vault.state.sync?.background;
    vault.onChange(async()=>{schedule();await stage()});
    syncView();schedule();
    $('password').value='';
    $('profile').textContent=name;
    $('avatar').textContent=Array.from(name)[0];
    $('unlock').hidden=true;
    $('app-phone').hidden=false;
    const profile=vault;
    window.healthShell={request:lifeRequest(profile,name),navigate,phone:true,
      async journalDraft(day,value){
        if(value===undefined)return profile.state.drafts?.[day]??null;
        await profile.change(state=>{
          state.drafts??={};
          if(value)state.drafts[day]=value;
          else delete state.drafts[day];
        },false);
        return null;
      }
    };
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

  }
  for(const item of items){
    const b=button(dst,catalog.labels[item.kind]+' · '+item.ticks/10+' 秒',()=>trash?restore(item):showReport(item),'card');
    tag(b,'small',new Date(item.stamp).toLocaleString()+(trash?' · 恢复或清理':' · 查看报告 ›'));
  }
}
function home(day){
  select('home');
  const date=selectedDay=typeof day==='string'?day:'';
  overview.box.hidden=!!date;
  const latest=vault.state.records.find(r=>!r.trash);
  overview.recent(latest?{source:'模拟测量',rate:latest.rate,seconds:latest.ticks/10,
    date:new Date(latest.stamp).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}),
    open:()=>showReport(latest)}:null);
  const owner=vault;
  window.healthShell.request('/api/v1/me/today').then(r=>r.json()).then(r=>{
    if(vault===owner)overview.update(r.items||[]);
  }).catch(()=>{if(vault===owner)overview.update([])});
  $('list-title').textContent=date?date+' 记录':'最近记录';
  $('reset').hidden=!date;
  list($('records'),vault.state.records.filter(r=>!r.trash&&(!date||r.day===date)));
}
window.addEventListener('replica-updated',()=>{
  if(!run&&tab==='home'&&!drawer.open)home(selectedDay);
});
function trash(){
  detail('回收站');
  list(tag(screen,'div'),vault.state.records.filter(r=>r.trash),true);
}
async function modify(item,mode){
  await vault.change(s=>{
    if(mode==='erase'){
      const key='ecg:'+ECGReplica.id(item.id);
      if(!s.records.find(r=>r.id===item.id)?.trash)throw Error('记录已恢复');
      const row=s.sync?.mirror?.[key];
      (s.removed??={})[key]=row?.revision&&!row.base?.trash?{base:row.revision}:true;
      if(s.sync?.mirror)delete s.sync.mirror[key];
      s.records=s.records.filter(r=>r.id!==item.id);
    }
    else s.records.find(r=>r.id===item.id).trash=mode==='trash';
  });
  if(mode==='erase')trash();else home();
}
function restore(item){
  detail('已删除的模拟记录',trash);
  tag(screen,'p',new Date(item.stamp).toLocaleString()+' · '+item.ticks/10+' 秒');
  button(screen,'恢复记录',()=>modify(item,'restore'),'primary');
  button(screen,'永久删除',()=>{if(confirm('仅永久删除本机副本？不会永久删除其他设备上的记录。'))modify(item,'erase')},'link');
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
    const stop=button(card,clip.source?'结束并查看':'结束并保存',finish,'primary');
    stop.id='stop';
    stop.disabled=true;
    stop.textContent='正在准备…';
    const step=()=>{
      if(!run||run.saving)return;
      const ticks=run.ticks=Math.min(planned,Math.max(1,Math.floor((Date.now()-stamp)/100)));
      const frame=clip.frames[ticks-1];
      if(stop.disabled&&ticks>=1){
        stop.disabled=false;stop.textContent=clip.source?'结束并查看':'结束并保存';
      }
      info.textContent='剩余 '+clock(Math.ceil((planned-ticks)/10))+'  ·  '+(frame[1]==null?'正在获取心率':formatRate(frame[1]));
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
  run.saving=true;clearTimeout(run.timer);$('stop').disabled=true;$('stop').textContent='正在保存…';
  const {id,kind,ticks,planned,stamp,clip}=run;
  const item={id,kind,ticks,planned,stamp,day:dateOf(new Date(stamp)),rate:summary(clip,ticks).rate,fingerprint:clip.fingerprint};
  try{
    if(!clip.source)await vault.change(s=>{if(!s.records.some(r=>r.id===id))s.records.unshift(item)});
  }catch{
    run.saving=false;problem();$('stop').disabled=false;$('stop').textContent='重试保存';return;
  }
  run=null;busy(false);
  await showReport(item,clip);
}
async function showReport(item,clip){
  const fromHome=tab==='home', day=selectedDay, top=window.scrollY;
  select('report');
  const id=version;
  const {kind,ticks}=item;
  clip=clip||await asset(kind);
  if(id!==version)return;
  if(item.fingerprint&&clip.fingerprint!==item.fingerprint){
    tag(screen,'p','波形版本已变化，无法还原原报告。');return;
  }
  const src=clip.source,m=summary(clip,ticks);
  current=src?()=>replay(item):fromHome?()=>{home(day);window.scrollTo(0,top)}:home;
  tag(screen,'h1',catalog.labels[kind]+' · 报告');
  const card=tag(screen,'div','','card');
  if(!src)button(card,'当天日记',()=>openLife('/journal?date='+item.day),'diary-action');
  tag(card,'small',(src?'公开回放':'模拟测量')+' · '+m.seconds+' 秒'+(ticks<item.planned?' · 提前结束':''));
  renderScreening(tag(card,'section','','screening'),{...m,source:src?'公开回放':'模拟测量'});
  if(Number.isFinite(m.rate))tag(card,'p','平均心率 '+formatRate(m.rate),'report-rate');
  const info=tag(card,'details','','signal-details');
  tag(info,'summary','查看波形与信号质量');
  const grid=tag(info,'div','','grid');
  for(const [label,value] of [['有效时长',m.usable.toFixed(1)+' 秒'],['质量通过率',m.quality.toFixed(1)+'%']])
    tag(tag(grid,'div',label),'strong',value);
  tag(info,'small','检出 R 峰 '+m.count+' 个');
  canvas(info);
  const seek=tag(info,'input');
  seek.type='range';seek.min=Math.min(40,ticks);seek.max=ticks;seek.value=ticks;
  seek.setAttribute('aria-label','浏览波形');seek.oninput=()=>paint(clip,+seek.value);
  info.ontoggle=()=>{
    if(info.open&&id===version){
      drawTrack('track',clip.frames.slice(0,ticks),ticks);
      seek.oninput();
    }
  };
  if(src){
    const technical=tag(card,'details');
    tag(technical,'summary','专业分析与来源');
    tag(technical,'p','逐搏分类 · '+Object.entries(m.classes).map(([k,v])=>k+' '+v).join('　'));
    if(kind==='mitdb_105'&&ticks===3000){
      tag(technical,'p','原库标注共 417 搏，其中室性早搏 12 搏。模型仅统计已分类心搏，需逐搏复核。');
    }
    tag(technical,'small',src.source+' · '+src.record+' · '+src.channel+' · '+src.hz+' → 360 Hz · '+src.license);
    for(const [a,b] of src.afib)if(a<m.seconds)tag(technical,'p','原库 AFIB 标注 '+a+' – '+Math.min(b,m.seconds)+' 秒');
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
          await vault.change(change,false);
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
$('measure').onclick=()=>begin('sim',600);
$('options').onclick=()=>$('setup').showModal();
document.addEventListener('click',e=>{if(!$('more').contains(e.target))$('more').open=false});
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
  if($('more').open){$('more').open=false;return true}
  const expanded=screen.querySelector('details[open]')||(!$('life').hidden&&shadow.querySelector('details[open]'));
  if(expanded){expanded.open=false;return true}
  if(tab==='home'&&!$('reset').hidden){home();return true}
  const close=!$('life').hidden&&shadow.querySelector('.hl-dialog-close');
  if(close){close.click();return true}
  if(run||mounting||tab==='live')return 'busy';
  if(!vault||tab==='home')return false;
  if(tab==='weekly-report')void openLife('/journal');else (current||home)();
  return true;
};
$('boot').hidden=true;
$('login').disabled=$('create').disabled=false;
