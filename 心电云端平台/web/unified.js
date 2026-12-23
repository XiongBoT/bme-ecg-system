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
  const nativeExport=document.documentElement.dataset.lifeExport==='android';
  let exportPort, exporting=false;
  if(nativeExport){
    window.addEventListener('message',event=>{
      if(event.data!=='ecg-save-profile'||event.ports.length!==1||exportPort)return;
      exportPort=event.ports[0];
    });
    // The shared profile screen still clicks its browser-only blob link after success.
    document.addEventListener('click',event=>{
      const a=event.target;
      if(a instanceof HTMLAnchorElement && a.protocol==='blob:' &&
          /^heartlife-export-\d{4}-\d\d-\d\d\.json$/.test(a.download))event.preventDefault();
    },true);
  }
  async function saveProfile(response,before){
    const failure=message=>Response.json({error:{code:'export_failed',message}},{status:409});
    if(!exportPort||exporting)return failure('暂时无法保存，请稍后重试。');
    exporting=true;
    try{
      const data=await response.clone().json();
      if(!active()||epoch!==before)return failure('账号已切换。');
      const json=JSON.stringify(data,null,2);
      if(new Blob([json]).size>8*1024*1024)return failure('资料较大，请在电脑端导出。');
      const result=await new Promise(resolve=>{
        exportPort.onmessage=e=>resolve(e.data);
        exportPort.postMessage(json);
      });
      if(!active()||epoch!==before)return failure('账号已切换。');
      if(result==='saved')return response;
      if(result==='cancelled')return failure('已取消导出。');
    }catch{
      // Do not expose private data in error messages.
    }finally{exportPort.onmessage=null;exporting=false}
    return failure('导出失败，请检查文件位置和可用空间。');
  }
  let initialized=false, epoch=-1, view, pending, current='', last='', shadow, panel, drawer, status, slide;
  let overview, lastList='', todayRequest=0, previousTop=0, pairTimer, pageRequest=0;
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
  // These are shortcuts to the read-only public catalog, never personal sessions.
  async function publicExamples(){
    const before=epoch;
    const current=()=>active()&&epoch===before&&state.unifiedCloud&&state.user?.username==='demo';
    if(!current())return;
    let options;
    try{options=await studioRequester(current)('options')}catch{return}
    if(!current()||!Array.isArray(options?.public_cases))return;
    const available=new Set(options.public_cases.filter(key=>typeof options.cases?.[key]==='string'));
    if(!available.size)return;
    const keys=[...new Set(['mitdb_105','nsrdb','svdb_801','afdb',...available])].filter(k=>available.has(k));
    const box=element('section','public-examples');
    box.id='public-examples';
    box.setAttribute('aria-labelledby','examples-title');
    const head=element('div','examples-head'), title=element('h2','','公开示例');
    title.id='examples-title';
    head.append(title,element('span','','PhysioNet · 5 分钟'));
    const grid=element('div','examples-grid');
    grid.id='examples-grid';
    for(const key of keys){
      const label=options.cases[key].replace(/^公开\s*·\s*/,'');
      const button=action(label,()=>{if(current())openStudio(null,null,null,key)},'example-pick');
      button.dataset.publicExample=key;
      button.setAttribute('aria-label',label+'，查看公开回放报告');
      grid.append(button);
    }
    if(keys.length>4){
      const all='全部 '+keys.length+' 段';
      const more=action(all,()=>{
        const expanded=grid.classList.toggle('expanded');
        more.textContent=expanded?'收起':all;
        more.setAttribute('aria-expanded',String(expanded));
      },'examples-more');
      more.setAttribute('aria-expanded','false');
      more.setAttribute('aria-controls',grid.id);
      head.append(more);
    }
    box.append(head,grid,element('div','examples-foot','点选查看报告，可申请 AI 解读。仅供教学，不计入个人记录。'));
    by('records-heading').closest('.page-heading').before(box);
  }
  async function today(){
    const before=epoch, id=++todayRequest;
    if(!active()||!panel.hidden||document.hidden)return;
    try{
      if(!view && !pending){
        pending=mount(before);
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
    ++pageRequest;current='';last='';mark('records');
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
    if(!last)return; // A late route must not reopen the panel after Back.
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
    if(state.unifiedCloud && typeof url==='string' && url.startsWith('/heartlife/api/v1/')){
      url=url.slice('/heartlife'.length);
    }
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
    if(nativeExport&&response.ok&&['/api/v1/me/export','/api/life-ui/me/export'].includes(url))
      return saveProfile(response,before);
    return response;
  }
  async function mount(before){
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
    const mounted=await window.healthShell.mount(target,ticket.ticket,'');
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
    const before=epoch, request=++pageRequest;
    const stale=()=>!active()||before!==epoch||request!==pageRequest||last!==path;
    const base=path.split(/[/?]/)[1];
    mark(base==='journal'||base==='weekly-report'?'journal':base==='plans'?'plans':['me','notifications'].includes(base)?'account':'discover');
    status.hidden=false;status.textContent='加载中…';
    by('life-host').hidden=true;
    try {
      // Several taps can await the same sign-in. Only the latest still owns
      // navigation, and Vue must finish its first mount before another push.
      if(pending)await pending;
      if(stale())return;
      if(renew){view?.destroy();view=null;current=''}
      if(!view){
        pending=mount(before);
        try{await pending}finally{if(epoch===before)pending=null}
        if(stale())return;
      }
      if(current!==path){
        pending=view.open(path);
        try{await pending}finally{if(epoch===before)pending=null}
        if(stale())return;
      }
      current=path;mark(shell.dataset.section);
      by('life-host').hidden=false;status.hidden=true;
      window.scrollTo(0,0);
    }catch(err){if(!stale())failure()}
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
  const cloudOrigin='https://62.234.150.104';
  let closeTransfer=()=>{};
  // Never share cookies or passwords. Only a user-opened, pinned HTTPS window
  // can receive data, after both sides confirm the destination account.
  function migrate(){
    closeDrawer();
    closeTransfer();
    const target=window.open(cloudOrigin+'/?desktop-import=1','_blank');
    if(!target){notice('请允许打开云端登录窗口后重试');return}
    transfer(target,cloudOrigin,false);
  }
  function transfer(peer,origin,receiving){
    const session=epoch, user=state.user.id;
    let stopped=false,approved=false,linked=false,busy=false,timer,profile,dest,sourceProfile;
    let checkpointUrl,legacyKey,inFlight;
    const valid=()=>!stopped&&active()&&session===epoch&&user===state.user?.id;
    const banner=element('div','sync-banner');
    const label=element('span','','等待另一端登录并确认…');
    const cancel=action('停止',()=>closeTransfer());
    banner.append(label,cancel);
    shell.querySelector('.topbar').after(banner);
    const conflicts=new Map();
    function send(type,body={}){
      if(valid()&&!peer.closed)peer.postMessage({channel:'ecg-desktop-v1',type,...body},origin);
    }
    closeTransfer=()=>{
      send('stop');stopped=true;
      clearInterval(timer);window.removeEventListener('message',receive);banner.remove();
    };
    function retry(message='暂时无法同步，联网后自动重试。请保留两个窗口。'){
      busy=false;inFlight=null;
      label.textContent=message;
    }
    function status(done,blocked){
      label.textContent=blocked?'有 '+blocked+' 项冲突或无法导入，已保留两端内容。':'已同步 '+done+' 项 · 两个窗口保持打开时自动补传';
    }
    async function digest(value){
      return new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)));
    }
    async function checkpoint(state,write=false){
      if(!valid()||sourceProfile!==view?.profile())throw Error('档案已切换');
      const options=write?{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({owner:user,version:state.version,receipts:state.receipts})}:{};
      const result=await (await api(checkpointUrl,options)).json();
      if(write){
        state.version=result.version;
        return;
      }
      // A 1.1.17 receipt might predate an edit whose response was lost.
      // Retain its compare-and-write guard, then confirm the actual contents.
      if(result.version===null){
        const prior=JSON.parse(localStorage.getItem(legacyKey)||'{}');
        for(const [key,row] of Object.entries(prior)){
          if(row.revision)result.receipts[key]={revision:row.revision};
        }
      }
      return result;
    }
    function checkpointError(){
      retry('无法核对本机同步进度，请检查可用空间并保留两个窗口，稍后自动重试。');
    }
    async function push(){
      if(!valid()||busy||!approved||!view)return;
      busy=true;
      try{
        const life=await view.exportLocal();
        const records=await (await api('/api/studio/desktop-items')).json();
        if(!valid())return;
        if(records.owner!==user||life.profile!==view.profile()||sourceProfile&&sourceProfile!==life.profile){
          closeTransfer();return;
        }
        sourceProfile=life.profile;
        const all=records.items.concat(life.items);
        const changes=[],present=new Set();
        if(!checkpointUrl){
          legacyKey='desktop-receipts:'+user+':'+sourceProfile+':'+dest+':'+profile;
          const scope=await digest(JSON.stringify([user,sourceProfile,dest,profile]));
          checkpointUrl='/api/studio/desktop-receipts/'+Array.from(scope,b=>b.toString(16).padStart(2,'0')).join('');
        }
        const state=await checkpoint().catch(()=>null);
        if(!state)return checkpointError();
        const saved=state.receipts;
        let dirty=false;
        for(const item of all){
          const key=item.type+':'+(item.id||item.day);
          present.add(key);
          const hash=btoa(String.fromCharCode(...await digest(JSON.stringify(item))));
          if(conflicts.get(key)===hash)continue;
          conflicts.delete(key);
          const old=saved[key],base=old?.revision??null;
          if(old?.hash===hash)continue;
          if(changes.length>=20)continue;
          if(old?.attempt&&old.attempt.hash!==hash){
            // Never apply an obsolete version as a write. Only ask whether
            // this exact content was stored before the interruption.
            changes.push({key,...old.attempt,base:'verify-only'});
          }else{
            if(item.type!=='ecg'&&!old?.attempt){
              saved[key]={revision:base,attempt:{hash,item}};
              dirty=true;
            }
            changes.push({key,hash,item,base});
          }
        }
        for(const key of conflicts.keys())if(!present.has(key))conflicts.delete(key);
        for(const key of Object.keys(saved)){
          if(!present.has(key)&&saved[key].attempt){
            saved[key]={revision:saved[key].revision};dirty=true;
          }
        }
        if(!valid())return;
        if(sourceProfile!==view?.profile())return closeTransfer();
        if(dirty){
          try{await checkpoint(state,true)}catch{return checkpointError()}
        }
        if(!valid())return;
        if(sourceProfile!==view?.profile())return closeTransfer();
        if(!changes.length){status(all.length-conflicts.size,conflicts.size);busy=false;return}
        const batchId=crypto.randomUUID();
        inFlight={batchId,state,changes,started:Date.now()};
        label.textContent='正在补传 '+changes.length+' 项…';
        send('batch',{dest,profile,changes,batchId});
      }catch{retry()}
    }
    async function finish(msg){
      const batch=inFlight;
      if(!batch||msg.batchId&&msg.batchId!==batch.batchId)return;
      if(sourceProfile!==view?.profile())return closeTransfer();
      // The original 1.1.17 receiver does not echo a batch id. Check all
      // returned key/hash pairs, including partial replies, before saving.
      const rows=new Map(batch.changes.map(row=>[row.key,row]));
      const results=[...msg.receipts,...msg.blocked];
      if(results.some(r=>rows.get(r.key)?.hash!==r.hash))return;
      if(new Set(results.map(r=>r.key)).size!==results.length)return;
      inFlight=null;
      const saved=batch.state.receipts;
      for(const r of msg.receipts){
        if(!r.revision)return retry();
        saved[r.key]={hash:r.hash,revision:r.revision};
      }
      for(const r of msg.blocked){
        if(rows.get(r.key).base!=='verify-only')conflicts.set(r.key,r.hash);
        saved[r.key]={revision:saved[r.key]?.revision??null};
      }
      if(results.length){
        try{await checkpoint(batch.state,true)}catch{return checkpointError()}
      }
      if(!valid())return;
      if(msg.failed||results.length!==rows.size)return retry();
      busy=false;
      // A reply only covers the exported snapshot. Check for newer edits,
      // unfinished probes and later batches before displaying "synced".
      return push();
    }
    async function receive(e){
      const msg=e.data;
      if(!valid()||e.source!==peer||e.origin!==origin||msg?.channel!=='ecg-desktop-v1')return;
      if(msg.type==='stop'){closeTransfer();return}
      if(!receiving){
        if(msg.type==='ready'&&!linked){
          if(!confirm('将本机「'+state.user.username+'」的模拟测量、已保存日记（含备注）、计划与打卡补传到云端「'+msg.name+'」？请确认是本人账号。保留两个窗口时，新内容也会同步。删除不会同步。')){
            closeTransfer();return;
          }
          dest=msg.dest;profile=msg.profile;approved=linked=true;return push();
        }else if(msg.type==='done'&&linked&&msg.dest===dest&&profile===msg.profile){
          return finish(msg);
        }
        return;
      }
      if(msg.type!=='batch'||busy||!approved||msg.dest!==user||msg.profile!==view?.profile())return;
      linked=true;busy=true;
      const receipts=[];
      const blocked=[];
      let failed=false;
      try{
        for(const row of msg.changes){
          if(!valid()||view?.profile()!==msg.profile)return;
          try{
            let result;
            if(row.item.type==='ecg'){
              const {type,...fields}=row.item;
              result=await (await api('/api/studio/desktop-import',{method:'POST',timeoutMs:60000,
                headers:{'Content-Type':'application/json'},body:JSON.stringify({...fields,owner:user})})).json();
            }else result=await view.importLocal(row.item,row.base);
            if(!result.revision)throw Error('未确认');
            receipts.push({key:row.key,hash:row.hash,revision:result.revision});
          }catch(err){
            if([409,422].includes(err.status)){blocked.push({key:row.key,hash:row.hash});continue}
            failed=true;break;
          }
        }
        if(msg.changes.some(row=>row.base==='verify-only'))label.textContent='正在核对上次补传结果…';
        else status(receipts.length,blocked.length);
        if(failed)retry();
        if(receipts.length&&valid()){void refresh();void today()}
      }finally{
        busy=false;
        send('done',{receipts,blocked,failed,dest:user,profile:msg.profile,batchId:msg.batchId});
      }
    }
    function tick(){
      if(!valid()||peer.closed){closeTransfer();return}
      if(!view?.profile())return;
      if(receiving){
        if(!approved){
          if(!confirm('允许这次来自电脑本机的补传写入云端「'+state.user.username+'」？仅在你刚刚主动打开补传时确认。')){
            closeTransfer();return;
          }
          approved=true;
          label.textContent='请返回本机窗口确认补传到 '+state.user.username;
        }
        if(!linked)send('ready',{dest:user,name:state.user.username,profile:view.profile()});
      }else if(approved){
        if(inFlight&&Date.now()-inFlight.started>90000)retry();
        return push();
      }
    }
    window.addEventListener('message',receive);
    timer=setInterval(tick,receiving?1800:15000);
    tick();
  }
  function openDuplex(){
    closeDrawer();closeTransfer();
    const target=window.open(cloudOrigin+'/?desktop-import=2','_blank');
    if(!target)return notice('请允许打开云端登录窗口后重试');
    duplex(target,cloudOrigin,false);
  }
  function duplex(peer,origin,receiver){
    const R=window.ECGReplica,session=epoch,user=state.user.id;
    const valid=()=>!stopped&&active()&&session===epoch&&state.user?.id===user&&
      (!account||view?.profile()===account.profile);
    const banner=element('div','sync-banner'),label=element('span','','等待两端登录和确认…');
    const options=element('div','sync-options');
    const retry=action('立即同步',()=>run());
    const token=crypto.randomUUID();
    let account,other,nonce,stopped=false,busy=false,timer,waiting,seen=0,sequence=0,last=0;
    const choices=Object.create(null);
    banner.append(label,options);
    if(!receiver)banner.append(retry);
    banner.append(action('停止',()=>closeTransfer()));
    shell.querySelector('.topbar').after(banner);
    function send(type,fields={}){
      if(!peer.closed)peer.postMessage({channel:'ecg-desktop-v2',type,nonce,...fields},origin);
    }
    closeTransfer=()=>{
      if(!stopped)send('stop');
      stopped=true;
      waiting?.reject(R.failure(403));
      window.removeEventListener('message',receive);
      clearInterval(timer);banner.remove();
    };
    function check(){
      if(!valid()||peer.closed||!account||!other)throw R.failure(403);
    }
    async function here(cmd){
      check();
      const {channel,after,known,item,base}=cmd;
      const payload=item?{item,base}:{after,...(known?{known}:{})};
      let reply;
      if(channel==='life')reply=await view.replica(payload);
      else if(channel==='ecg'){
        reply=await (await api('/api/studio/replica',{method:'POST',timeoutMs:60000,
          headers:{'Content-Type':'application/json'},body:JSON.stringify({...payload,owner:user})})).json();
      }else throw R.failure(400);
      check();
      if(item){
        window.dispatchEvent(new Event('replica-updated'));
        if(channel==='ecg')void refresh();else void today();
      }
      return reply;
    }
    function there(cmd){
      check();
      return new Promise((resolve,reject)=>{
        const id=++sequence;
        const timeout=setTimeout(()=>reject(R.failure(503)),65000);
        waiting={resolve,reject,id,timeout};
        send('request',{id,cmd});
      }).finally(()=>{clearTimeout(waiting.timeout);waiting=null});
    }
    function conflict(row){
      const {left,right,key}=row;
      const title=left.item.day||left.item.title||new Date(left.item.stamp).toLocaleString();
      const text=x=>x.type==='journal'?[x.trash?'回收站':'已保存','睡眠 '+(x.entry.sleep_minutes??'—'),
        '活动 '+(x.entry.activity_minutes??'—'),x.entry.mood,...x.entry.symptom_tags,x.entry.note].filter(Boolean).join(' · '):
        x.type==='plan'?[x.title,x.active?'启用':'暂停','周'+x.weekdays.join('、'),x.reminder_time,
          '打卡 '+x.checks.join('、')].join(' · '):x.trash?'回收站':'已保存';
      options.append(action('核对 '+title,()=>{
        const preview=title+'\n本机 '+text(left.item)+'\n云端 '+text(right.item);
        let side;
        if(confirm(preview+'\n采用本机版本同步到两端？取消可继续选择。'))side='local';
        else if(confirm(preview+'\n采用云端版本同步到两端？取消保留两端原状。'))side='cloud';
        if(side){choices[key]={side,local:left.revision,cloud:right.revision};void run()}
      }));
    }
    async function run(){
      if(busy||!other||receiver)return;
      busy=retry.disabled=true;
      label.textContent='正在核对两端记录…';
      options.replaceChildren();
      try{
        const raw=new TextEncoder().encode(JSON.stringify(['duplex',user,account.profile,other.owner,other.profile]));
        const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',raw));
        const url='/api/studio/desktop-receipts/'+Array.from(digest,b=>b.toString(16).padStart(2,'0')).join('');
        check();
        const state=await (await api(url)).json();
        const save=async()=>{
          check();
          const result=await (await api(url,{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({owner:user,version:state.version,receipts:state.receipts})})).json();
          state.version=result.version;
        };
        const result=await R.reconcile(here,account,there,other,state.receipts,save,choices);
        check();
        const count=result.conflicts.length+result.blocked;
        label.textContent=count?'有 '+count+' 项需核对，已保留两端数据。'+
          (result.blocked?'其中 '+result.blocked+' 项版本变化或数据校验失败，将自动重试。':''):
          '双向同步完成 · 保持两个窗口打开可自动同步';
        for(const row of result.conflicts)conflict(row);
        send('done',{count});
      }catch(e){
        label.textContent=e.status===409?'同步期间数据已变化，稍后重新核对。':'同步未完成，请检查登录、版本和网络。保留两个窗口将自动重试。';
      }finally{
        for(const key of Object.keys(choices))delete choices[key];
        busy=retry.disabled=false;last=Date.now();
      }
    }
    async function receive(e){
      const msg=e.data;
      if(!valid()||e.source!==peer||e.origin!==origin||msg?.channel!=='ecg-desktop-v2'||!account)return;
      if(msg.type==='stop'&&(!nonce||msg.nonce===nonce))return closeTransfer();
      if(!receiver&&!other&&msg.type==='ready'&&msg.nonce&&msg.account?.owner&&msg.account.profile){
        nonce=msg.nonce;
        if(!confirm('本机「'+state.user.username+'」与云端「'+msg.name+'」双向同步模拟测量和报告、已保存的日记（含备注）、计划与打卡？移入回收站和恢复也会同步，永久删除仅限各自本地。请确认两端都是本人账号。'))return closeTransfer();
        other=msg.account;
        return run();
      }
      if(!nonce||msg.nonce!==nonce)return;
      if(!receiver){
        if(msg.type==='reply'&&waiting&&waiting.id===msg.id){
          if(msg.status)waiting.reject(R.failure(msg.status));else waiting.resolve(msg.data);
        }
        return;
      }
      if(msg.type==='done'){
        label.textContent=msg.count?'请在本机窗口核对冲突':'双向同步完成 · 两个窗口保持打开时自动同步';
        return;
      }
      if(msg.type!=='request'||!Number.isSafeInteger(msg.id)||msg.id<=seen||busy)return;
      seen=msg.id;busy=true;
      try{send('reply',{id:msg.id,data:await here(msg.cmd)})}
      catch(e){send('reply',{id:msg.id,status:e.status||503})}
      finally{busy=false}
    }
    function tick(){
      if(!valid()||peer.closed)return closeTransfer();
      if(!view?.profile())return;
      if(!account)account={owner:user,profile:view.profile()};
      if(receiver){
        if(!nonce){
          if(!confirm('允许本次打开窗口的电脑读取并更新云端「'+state.user.username+'」的模拟测量、日记、计划与打卡，包括回收站？仅在你主动从本人电脑发起双向同步时确认。'))return closeTransfer();
          nonce=token;other=true;
          label.textContent='请返回本机窗口确认双向同步';
        }
        if(!seen)send('ready',{account,name:state.user.username});
      }else if(other&&Date.now()-last>=20000)void run();
    }
    window.addEventListener('message',receive);
    timer=setInterval(tick,1500);tick();
  }

  function receiveDesktop(){
    const mode=new URLSearchParams(location.search).get('desktop-import');
    if(!state.unifiedCloud||!window.opener||location.origin!==cloudOrigin||
       !['1','2'].includes(mode))return;
    try{
      const from=new URL(document.referrer);
      if(from.protocol==='http:'&&from.hostname==='127.0.0.1'&&from.port)
        (mode==='2'?duplex:transfer)(window.opener,from.origin,true);
    }catch{/* Missing referrer is not a trusted transfer. */}
  }

  // A reload in this tab can restore unfinished text while the login is valid.
  // The session secret stays outside web storage. Account changes invalidate it.
  async function sessionDraft(day,value,session){
    const enc=new TextEncoder();
    const slot='journal:'+state.user.id+':'+day;
    const secret=state.csrf;
    if(!secret||epoch!==session||!active())throw Error('登录已切换');
    const key=await crypto.subtle.importKey('raw',await crypto.subtle.digest('SHA-256',enc.encode(secret)),
      'AES-GCM',false,['encrypt','decrypt']);
    if(!active()||epoch!==session)throw Error('登录已切换');
    const params=iv=>({name:'AES-GCM',iv,additionalData:enc.encode(slot)});
    if(value===null){sessionStorage.removeItem(slot);return null}
    if(value===undefined){
      const text=sessionStorage.getItem(slot);
      if(!text)return null;
      const bytes=Uint8Array.from(atob(text),c=>c.charCodeAt(0));
      const plain=await crypto.subtle.decrypt(params(bytes.slice(0,12)),key,bytes.slice(12));
      return JSON.parse(new TextDecoder().decode(plain));
    }
    const iv=crypto.getRandomValues(new Uint8Array(12));
    const data=await crypto.subtle.encrypt(params(iv),key,enc.encode(JSON.stringify(value)));
    if(!active()||epoch!==session)throw Error('登录已切换');
    sessionStorage.setItem(slot,btoa(String.fromCharCode(...iv,...new Uint8Array(data))));
    return null;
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
    if(!paired&&location.hostname==='127.0.0.1'){
      group.prepend(action('双向同步',openDuplex),action('补传到云端',migrate));
    }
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
        if(state.unifiedCloud)return sessionDraft(day,value,session);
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
    latest();void publicExamples();void today();void connection();receiveDesktop();
    pairTimer=setInterval(()=>{void connection();if(panel.hidden&&!shell.hidden)void today()},15000);
  }
  function reset(){
    if(!initialized)return;
    closeTransfer();
    epoch=-1;current=last='';slide=null;lastList='';previousTop=0;clearInterval(pairTimer);overview.reset();
    by('public-examples')?.remove();
    closeDrawer();
    for(const fold of shell.querySelectorAll('.health-annotations'))fold.open=false;
    view?.destroy();view=null;pending=null;shadow.replaceChildren();panel.hidden=true;
    by('health-avatar').textContent='';
  }
  return {active,start,reset,journal,back,latest};
})();
