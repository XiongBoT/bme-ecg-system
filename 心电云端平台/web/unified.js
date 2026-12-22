'use strict';
// One navigation stack. Lifestyle views share the page, never the ECG credentials.
window.UnifiedHealth = (() => {
  const by = id => document.getElementById(id);
  const shell = by('workspace-shell');
  const tabs = [
    ['journal','日记','M5 3h14v18H5zM3 7h4M3 12h4M3 17h4M10 8h6M10 12h5'],
    ['plans','计划','M4 5h16v16H4zM8 3v4M16 3v4M4 10h16M9 15l2 2 4-4'],
    ['discover','发现','M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M16 8l-3 5-5 3 3-5z']
  ];
  const paths = {journal:'/journal', plans:'/plans', discover:'/community'};
  const secondary = [['/community','社区'],['/knowledge','百科'],['/challenges','挑战']];
  const paired = location.hostname === 'workbench.invalid';
  let initialized=false, epoch=-1, view, pending, current='', last='', shadow, panel, drawer, status, slide;
  let overview, lastList='', todayRequest=0, previousTop=0, pairTimer;
  const active = () => epoch===state.epoch && state.ready;
  function element(tag, name, label) {
    const el=document.createElement(tag);
    el.className=name;
    if(label)el.textContent=label;
    return el;
  }
  function action(label, click, name='button secondary'){
    const el=element('button',name,label);
    el.type='button';el.onclick=click;return el;
  }
  function closeDrawer(){if(drawer?.open)drawer.close()}
  function showDrawer(){
    if(!active()||drawer.open||!by('studio-root').hidden||shadow.querySelector('dialog[open],.hl-dialog-content'))return;
    drawer.showModal();drawer.scrollTop=0;
  }
  function mark(tab){
    shell.dataset.section=tab;
    for (const el of shell.querySelectorAll('[data-health-tab]')){
      if(el.dataset.healthTab===tab)el.setAttribute('aria-current','page');
      else el.removeAttribute('aria-current');
    }
    for(const id of ['nav-records','desktop-nav-records']){
      if(tab==='records')by(id).setAttribute('aria-current','page');
      else by(id).removeAttribute('aria-current');
    }
    panel.hidden = tab==='records';
    by('health-discover').hidden=tab!=='discover';
    by('health-subback').hidden=tab!=='account'&&current!=='/weekly-report';
    for (const btn of by('health-discover').children){
      btn.setAttribute('aria-pressed',String(current.startsWith(btn.dataset.page)));
    }
  }
  function latest(){
    if(!active()||!overview)return;
    const filtered=state.page||Object.values(state.filters).some(v=>v && v!=='false');
    overview.box.hidden=!!filtered;
    if(filtered)return;
    const s=state.sessions[0];
    const key=JSON.stringify([s?.session_id,s?.sample_count,s?.upload_status,s?.studio?.rate]);
    if(key===lastList)return;
    lastList=key;
    const canOpen=s && !s.trashed_at && s.source!=='unknown' && s.upload_status==='complete' && s.sample_count>0 && s.sample_count<=108000;
    overview.recent(!s?null:{
      source:s.source==='serial'?'设备记录':s.source==='demo'?'模拟测量':s.source==='replay'?'历史回放':'测量记录',
      date:new Date(s.started_utc||s.received_at).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}),
      seconds:Math.round(s.sample_count/36)/10,rate:s.studio?.rate,
      open:canOpen?()=>openStudio(s.session_id):null
    });
  }
  async function today(){
    const before=epoch, id=++todayRequest;
    if(!active()||!panel.hidden||document.hidden)return;
    try{
      if(!view && !pending){
        pending=mount('',before);
        try{await pending}finally{if(epoch===before)pending=null}
      }else if(pending)await pending;
      if(!active()||before!==epoch||!view)return;
      const data=await view.today();
      if(id===todayRequest&&active()&&before===epoch)overview.update(data.items||[]);
    }catch{/* Measurement remains usable without the diary service. */}
  }
  async function connection(){
    if(paired||!active()||document.hidden||by('pair-phone').hidden)return;
    const before=epoch;
    try{
      const r=await fetch('/pair/status',{cache:'no-store'});
      const info=await r.json();
      if(active()&&before===epoch)by('pair-phone').textContent=info.state==='online'?'手机已连接 · 配对码':info.state==='idle'?'手机离线 · 重新配对':'连接手机 · 扫码';
    }catch{if(active()&&before===epoch)by('pair-phone').textContent='查看手机连接'}
  }
  function records(date){
    closeDrawer();
    if(!active())return;
    current='';last='';mark('records');
    MobileUI.show('records',{load:false});
    if(/^20\d\d-\d\d-\d\d$/.test(date||'')){
      by('filters').reset();
      by('date-from').value=by('date-to').value=date;
      by('filters').requestSubmit();
    }
    latest();void today();
    window.scrollTo(0,date?0:previousTop);previousTop=0;
  }
  function navigate(tab,path,date){
    if(!active())return;
    if(tab==='records'){records(date);return}
    if(tab==='expired'){failure();return}
    current=path;
    mark(tab);
    window.scrollTo(0,0);
  }
  function failure(){
    if(!active())return;
    status.hidden=false;
    status.replaceChildren(document.createTextNode('暂时无法打开此页。'),action('重新加载',()=>open(last||'/journal',true)));
    by('life-host').hidden=true;
  }
  async function request(url, init={}){
    if(!active() || typeof url!=='string'||!url.startsWith('/api/v1/')) throw Error('请求已过期');
    const before=epoch;
    const headers=new Headers(init.headers);
    if(!paired){
      url=url.replace('/api/v1/','/api/life-ui/');
      headers.set('X-Life-CSRF',headers.get('X-CSRF-Token')||'');
      headers.set('X-CSRF-Token',state.csrf);
    }
    const response=await fetch(url,{...init,headers,cache:'no-store'});
    if(!active()||epoch!==before)throw Error('账号已切换');
    if(response.status===401&&!url.endsWith('/auth/workbench'))failure();
    return response;
  }
  async function mount(path, before){
    const ticket=await (await api('/api/heartlife/open',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({login_only:true})})).json();
    if(!active()||before!==epoch)return;
    await import('/life-assets/app.js');
    if(!active()||before!==epoch)return;
    const target=element('div','hl-shell');
    const css=element('link','');
    css.rel='stylesheet';css.href='/life-assets/app.css';
    const theme=element('link','');theme.rel='stylesheet';theme.href='/assets/unified.css';
    shadow.replaceChildren(css,theme,target);
    const mounted=await window.healthShell.mount(target,ticket.ticket,path);
    if(!active()||before!==epoch){mounted.destroy();return}
    view=mounted;
  }
  async function open(path, renew=false){
    closeDrawer();
    if(!active())return;
    if(panel.hidden)previousTop=window.scrollY;
    if(!paired && panel.hidden && !history.state?.healthPage)history.pushState({healthPage:true},'');
    if(shell.dataset.mobileView!=='records')MobileUI.show('records',{load:false});
    last=path;
    const before=epoch;
    const base=path.split(/[/?]/)[1];
    mark(base==='journal'||base==='weekly-report'?'journal':base==='plans'?'plans':['me','notifications'].includes(base)?'account':'discover');
    status.hidden=false;status.textContent='加载中…';
    by('life-host').hidden=true;
    try {
      if(pending)await pending;
      if(!active()||before!==epoch)return;
      if(renew){view?.destroy();view=null}
      if(!view){
        pending=mount(path,before);
        try{await pending}finally{if(epoch===before)pending=null}
      }
      if(!active()||before!==epoch)return;
      if(last!==path){if(!last)records();return}
      if(current!==path)await view.open(path);
      if(!active()||before!==epoch||last!==path)return;
      current=path;mark(shell.dataset.section);
      by('life-host').hidden=false;status.hidden=true;
      window.scrollTo(0,0);
    }catch(err){if(before===epoch && last===path)failure()}
  }
  function journal(stamp){
    const d=new Date(stamp||Date.now());
    const day=Number.isFinite(d.getTime())?new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,10):'';
    return open('/journal'+(day?'?date='+day:''));
  }
  function back(){
    if(!active())return false;
    const dialog=shadow?.querySelector('dialog[open]');
    if(dialog){if(dialog.requestClose)dialog.requestClose();else dialog.close();return true}
    const close=shadow?.querySelector('.hl-dialog-close');
    if(close&&!panel.hidden){close.click();return true}
    if(drawer.open){closeDrawer();return true}
    if(!panel.hidden && ['plans','journal'].some(tab=>current.startsWith('/'+tab))){
      const expanded=shadow.querySelector('details[open]');
      if(expanded){expanded.open=false;return true}
    }
    if(panel.hidden)return false;
    if(/^\/(knowledge|community)\//.test(current))void open('/'+current.split('/')[1]);
    else if(current==='/weekly-report')void open('/journal');
    else if(current.startsWith('/users/'))void open('/community');
    else if(/^\/(me|notifications)(?:[?/]|$)/.test(current)){records();showDrawer()}
    else records();
    return true;
  }
  function setup(){
    initialized=true;
    window.healthShell={request,navigate,myWeek:async(week,timezone)=>{
      if(!active())throw Error('登录状态已变化');
      const before=epoch;
      const query=new URLSearchParams({week_start:week,timezone:timezone||'Asia/Shanghai'});
      const data=await (await api('/api/studio/my-week?'+query)).json();
      if(!active()||before!==epoch)throw Error('登录状态已变化');
      return data;
    }};
    panel=element('section','health-page');
    panel.hidden=true;
    const discover=element('div','health-switch');discover.id='health-discover';
    for(const [path,label] of secondary){
      const b=action(label,()=>open(path),'segment');b.dataset.page=path;discover.append(b);
    }
    status=element('p','health-status');status.setAttribute('role','status');
    const host=element('div','');host.id='life-host';shadow=host.attachShadow({mode:'open'});
    const prefs=()=>{
      host.dataset.size=document.documentElement.dataset.healthText||'standard';
      host.dataset.contrast=document.documentElement.dataset.healthContrast||'standard';
    };
    prefs();
    new MutationObserver(prefs).observe(document.documentElement,{attributes:true,attributeFilter:['data-health-text','data-health-contrast']});
    const sub=action('‹ 返回',back,'sub-back');sub.id='health-subback';
    panel.append(discover,sub,status,host);
    shell.querySelector('main').after(panel);
    for(const [tab,label,icon] of tabs){
      for(const anchor of ['nav-devices','nav-device']){
        const btn=action(label,()=>open(paths[tab]),'health-tab');
        btn.dataset.healthTab=tab;
        btn.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+icon+'"/></svg><span>'+label+'</span>';
        by(anchor).before(btn);
      }
    }
    for(const id of ['nav-records','desktop-nav-records']){
      by(id).querySelector('span').textContent='心电';
      by(id).onclick=()=>records();
    }
    for(const id of ['nav-account','desktop-nav-account'])by(id).onclick=showDrawer;
    const head=shell.querySelector('.topbar');
    const avatar=action('',showDrawer,'health-avatar');
    avatar.id='health-avatar';avatar.setAttribute('aria-label','打开个人菜单');
    head.prepend(avatar);
    drawer=element('dialog','health-drawer');
    drawer.setAttribute('aria-label','我的');
    const close=action('×',closeDrawer,'drawer-close');close.setAttribute('aria-label','关闭个人菜单');
    const strip=shell.querySelector('.account-strip');
    const group=by('account-heartlife-group');
    const item=(name,id)=>action(name,()=>{closeDrawer();by(id).click()});
    by('heartlife-entry').hidden=true;
    group.replaceChildren(by('heartlife-entry'),action('个人资料与家庭',()=>open('/me')),action('私人周报',()=>open('/weekly-report')),
      action('消息',()=>open('/notifications')),item('设备与绑定','virtual-manage'),item('存储与回收','studio-storage'));
    strip.querySelector('.account-grid').prepend(group);
    drawer.append(close,strip);
    drawer.addEventListener('click',e=>{
      if(e.target===drawer&&e.clientX>drawer.getBoundingClientRect().right)closeDrawer();
      if(e.target.closest('button,a')&&!group.contains(e.target))closeDrawer();
    });
    document.body.append(drawer);
    const tools=shell.querySelector('.more-tools>div');
    tools.prepend(by('open-studio'),by('virtual-manage'),by('trash-shortcut'));
    by('studio-storage').hidden=true;
    const quick=action('',()=>window.HealthAssistant.quickStart(quick.dataset.device),'button primary');
    quick.id='quick-sim';quick.hidden=true;
    by('health-measure-open').before(quick,by('live-resume'));
    const home=shell.querySelector('.health-home');
    overview=ECGHealth.overview(home,()=>open('/plans'));
    home.after(overview.box);
    const combo=element('div','day-zone');
    home.before(combo);combo.append(home,by('personal-strip'),overview.box);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden){void today();void connection()}});
    window.HealthAssistant.updateShortcut();
    by('health-trends-open').textContent='查看趋势';
    const more=shell.querySelector('.more-tools');
    by('health-trends-open').after(more);
    tools.prepend(by('health-trends-open'));
    tools.addEventListener('click',e=>{if(e.target.closest('button'))more.open=false});
    document.addEventListener('click',e=>{if(!more.contains(e.target))more.open=false});
    by('filters-toggle').textContent='筛选';
    const clear=action('清除筛选',()=>by('reset-filters').click());
    clear.id='health-clear';clear.hidden=true;
    by('filters-toggle').before(clear);
    by('filter-panel').addEventListener('toggle',()=>{
      if(by('filter-panel').open&&window.matchMedia('(max-width: 720px)').matches)
        by('filter-panel').scrollIntoView({block:'nearest'});
    });
    const syncFilter=()=>{
      clear.hidden=by('filter-summary').textContent==='全部记录';
      by('records-heading').textContent=by('trash-filter').value==='true'?'回收站':clear.hidden?'最近记录':'筛选结果';
    };
    new MutationObserver(syncFilter).observe(by('filter-summary'),{subtree:true,childList:true,characterData:true});
    if(paired){
      by('preview-report').hidden=true;
      by('forget-login').hidden=true;
    }
    by('refresh').querySelector('span').textContent='刷新';
    by('filter-panel').open=false;
    for(const [id,label] of [['annotation-panel','波形片段标注'],['review-panel','人工复核']]){
      const section=by(id);
      const fold=element('details','health-annotations');
      section.before(fold);
      fold.append(element('summary','',label),section);
    }
    if(!paired)window.addEventListener('popstate',()=>{
      if(active() && !panel.hidden)records();
    });
    document.addEventListener('touchstart',e=>{
      const p=e.touches[0];
      slide=active()&&e.touches.length===1&&(drawer.open||p.clientX<32)&&
        !e.target.closest('input,select,textarea,canvas')?p:null;
    },{passive:true});
    document.addEventListener('touchend',e=>{
      if(!slide)return;
      const dx=e.changedTouches[0].clientX-slide.clientX,dy=e.changedTouches[0].clientY-slide.clientY;slide=null;
      if(Math.abs(dx)<Math.max(56,Math.abs(dy)*1.8))return;
      if(drawer.open&&dx<0)closeDrawer();
      else if(dx>0&&!document.querySelector('dialog[open]')&&!shadow.querySelector('.hl-dialog-content'))showDrawer();
    },{passive:true});
    document.addEventListener('keydown',e=>{
      if(e.key==='Escape'&&!document.querySelector('dialog[open]')&&!shadow.querySelector('dialog[open],.hl-dialog-content'))back();
    });
  }
  function start(){
    if(active())return;
    if(!initialized)setup();
    epoch=state.epoch;
    const session=epoch;
    let writes=Promise.resolve();
    window.healthShell.journalDraft=(day,value)=>{
      const route='/api/studio/journal-draft/'+(paired?'linked':'desktop')+'/'+day;
      const job=writes.then(async()=>{
        if(!active()||epoch!==session)throw Error('登录已切换');
        const payload=value===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({draft:value})};
        const data=await (await api(route,payload)).json();
        if(!active()||epoch!==session)throw Error('登录已切换');
        return data.draft||null;
      });
      writes=job.catch(()=>{});
      return job;
    };
    shell.classList.add('unified');
    by('companion-start').hidden=true;
    by('health-avatar').textContent=state.user.username.slice(0,1).toUpperCase();
    by('records-heading').textContent='最近记录';
    by('health-clear').hidden=true;
    by('study-record').textContent='测量报告与解读';
    by('preview-report').textContent='打印预览';
    by('health-home-title').textContent='心电测量';
    by('quick-sim').hidden=true;
    by('quick-sim').dataset.device='';
    by('health-measure-open').textContent='发起测量';
    by('account-heartlife-group').hidden=false;
    mark('records');
    latest();void today();void connection();
    pairTimer=setInterval(()=>{void connection();if(panel.hidden&&!shell.hidden)void today()},15000);
  }
  function reset(){
    if(!initialized)return;
    epoch=-1;current=last='';slide=null;lastList='';previousTop=0;clearInterval(pairTimer);overview.reset();
    closeDrawer();
    for(const fold of shell.querySelectorAll('.health-annotations'))fold.open=false;
    view?.destroy();view=null;pending=null;shadow.replaceChildren();panel.hidden=true;
    by('health-avatar').textContent='';
  }
  return {active,start,reset,journal,back,latest};
})();
