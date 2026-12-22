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
  let initialized=false, epoch=-1, view, pending, current='', last='', shadow, panel, drawer, status, link, slide;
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
    void refreshLink();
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
    window.scrollTo(0,0);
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
  async function mount(path, payload, before){
    const ticket=await (await api('/api/heartlife/open',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(payload)})).json();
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
  async function open(path, renew=false, payload={login_only:true}){
    closeDrawer();
    if(!active())return;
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
        pending=mount(path,payload,before);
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
  async function refreshLink(){
    const before=epoch;
    by('health-consent').disabled=true;
    try{
      const data=await (await api('/api/heartlife/link')).json();
      if(!active()||before!==epoch)return;
      link=data;
      by('health-consent').textContent=!link.local_login?'切换心电授权':link.linked?'管理心电授权':'周报心电授权';
      by('health-consent').disabled=false;
    }catch{if(before===epoch)by('health-consent').textContent='暂时无法读取授权'}
  }
  function consent(){
    if(!link||!active())return;
    const review=by('health-review');
    if(review.open)return;
    const replace=link.linked&&!link.local_login, revoke=link.linked&&!replace;
    by('health-scope').hidden=revoke;
    by('health-allow').checked=replace&&link.measurement_allowed;
    by('health-explain').textContent=replace?
      '将心电摘要授权切换到当前档案。旧档案将失去查看和测量权限，原日记和计划保留，不会合并。':
      revoke?'当前档案可查看心电摘要'+(link.measurement_allowed?'、发起定时测量':'')+'。解除后仍可在心电页查看记录。':
      '允许当前档案在私人周报中查看实采心电摘要。模拟记录仅显示在心电页。';
    const submit=by('health-accept');
    submit.textContent=replace?'确认切换':revoke?'解除授权':'允许同步';
    submit.onclick=async()=>{
      if(submit.disabled)return;
      submit.disabled=true;
      const before=epoch;
      try{
        if(revoke){
          await api('/api/heartlife/link',{method:'DELETE'});
          if(!active()||before!==epoch)return;
          view?.destroy();view=null;records();
        }else{
          const payload={measurement_allowed:by('health-allow').checked};
          if(replace)payload.replace_subject=link.subject_id;
          await open('/weekly-report',true,payload);
        }
        if(active()&&before===epoch){review.close();closeDrawer();void refreshLink()}
      }catch{by('health-explain').textContent='授权未更新，请关闭后重试。'}
      finally{submit.disabled=false}
    };
    review.showModal();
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
    window.healthShell={request,navigate,permissions:async()=>{
      await refreshLink();
      if(active()&&link&&!by('health-consent').disabled)consent();
      else if(active())showDrawer();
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
    const permissions=action('周报心电授权',consent);permissions.id='health-consent';
    const item=(name,id)=>action(name,()=>{closeDrawer();by(id).click()});
    by('heartlife-entry').hidden=true;
    group.replaceChildren(by('heartlife-entry'),action('个人资料与家庭',()=>open('/me')),action('私人周报',()=>open('/weekly-report')),
      action('消息',()=>open('/notifications')),item('设备与绑定','virtual-manage'),item('存储与回收','studio-storage'),permissions);
    strip.querySelector('.account-grid').prepend(group);
    drawer.append(close,strip);
    drawer.addEventListener('click',e=>{
      if(e.target===drawer&&e.clientX>drawer.getBoundingClientRect().right)closeDrawer();
      if(e.target.closest('button,a')&&!group.contains(e.target))closeDrawer();
    });
    document.body.append(drawer);
    const review=element('dialog','health-review');review.id='health-review';
    review.innerHTML='<h2>心电授权</h2><p id="health-explain"></p><label id="health-scope"><input id="health-allow" type="checkbox">允许发起定时测量</label><div><button class="button secondary" type="button">取消</button><button id="health-accept" class="button primary" type="button"></button></div>';
    review.querySelector('button').onclick=()=>review.close();
    document.body.append(review);
    const tools=shell.querySelector('.more-tools>div');
    tools.prepend(by('open-studio'),by('virtual-manage'),by('trash-shortcut'));
    by('studio-storage').hidden=true;
    by('health-measure-open').after(by('live-resume'));
    by('health-trends-open').after(shell.querySelector('.more-tools'));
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
    shell.classList.add('unified');
    by('companion-start').hidden=true;
    by('health-avatar').textContent=state.user.username.slice(0,1).toUpperCase();
    by('records-heading').textContent='最近记录';
    by('health-clear').hidden=true;
    by('study-record').textContent='测量报告与解读';
    by('preview-report').textContent='打印预览';
    by('health-home-title').textContent='心电测量';
    by('account-heartlife-group').hidden=false;
    mark('records');
  }
  function reset(){
    if(!initialized)return;
    epoch=-1;link=null;current=last='';slide=null;
    closeDrawer();by('health-review').close();
    for(const fold of shell.querySelectorAll('.health-annotations'))fold.open=false;
    view?.destroy();view=null;pending=null;shadow.replaceChildren();panel.hidden=true;
    by('health-avatar').textContent='';
  }
  return {active,start,reset,journal,back};
})();
