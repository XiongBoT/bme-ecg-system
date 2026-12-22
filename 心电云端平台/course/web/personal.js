// All writes go through the original workspace's cookie, user and CSRF checks.
export function personal({$,api,openStudio,reloadList,current}){
  const life=new AbortController(),dialog=$('personal-dialog'),feedback=$('personal-feedback');
  const listen=(id,fn)=>$(id).addEventListener('click',fn,{signal:life.signal});
  let data,view='device',revision=0,busy=false,active=null,seen=null;
  const monitor=task=>{
    if(!current()||!task)return;
    seen=task.id;
    openStudio(null,task);
  };
  function showActions(){
    const quick=$('quick-sim'), normal=$('health-measure-open');
    normal.hidden=!!active;
    if(!quick)return;
    const code=data?.device?.code||'';
    quick.hidden=!!active||!code;
    quick.dataset.device=code;
    normal.classList.toggle('primary',!code);
    normal.classList.toggle('secondary',!!code);
    normal.textContent=code?'设置':'发起测量';
    normal.setAttribute('aria-label',code?'测量设置，选择设备、时长或信号':'发起测量');
  }
  function sync(tasks){
    if(!current())return;
    const next=tasks.find(t=>t.simulation&&['queued','accepted','recording','uploading'].includes(t.status));
    if(active&&!next)refresh();
    active=next;
    $('live-resume').hidden=!active;
    showActions();
    $('device-measure').textContent=active?'查看同步波形':'发起测量';
    if(active)$('live-resume').textContent='查看同步波形 · '+active.duration_s/60+' 分钟';
    if(active&&new URLSearchParams(location.search).get('from')!=='heartlife'&&active.id!==seen&&(!window.UnifiedHealth?.active()||$('workspace-shell').dataset.section==='records')&&window.innerWidth>=900&&!document.hidden&&!document.querySelector('dialog[open]')&&
       !$('workspace-shell').hidden&&!document.querySelector('input:focus,textarea:focus,select:focus'))monitor(active);
  }
  listen('live-resume',()=>monitor(active));
  const fmt=bytes=>bytes>=1048576?(bytes/1048576).toFixed(2)+' MB':(bytes/1024).toFixed(1)+' KB';
  const request=async(path,method='GET',payload)=>{
    if(!current())throw Error('登录已变化');
    const options={method,timeoutMs:90000};
    if(payload){options.body=JSON.stringify(payload);options.headers={'Content-Type':'application/json'}}
    const response=await api('/api/studio/'+path,options);
    const body=await response.json();
    if(!current())throw Error('登录已变化');
    return body;
  };
  function actions(){
    const dst=$('personal-content');
    dst.replaceChildren();
    const add=(tag,text,cls='')=>{
      const node=document.createElement(tag);node.className=cls;node.textContent=text;dst.append(node);return node;
    };
    const button=(id,label,fn,primary=false)=>{
      const b=add('button',label,'button '+(primary?'primary':'secondary'));
      b.type='button';b.id=id;b.onclick=fn;b.disabled=busy;
    };
    if(view==='storage'){
      $('personal-title').textContent='模拟与回放记录';
      add('h3',data.count+' 条记录 · '+fmt(data.total));
      add('p','仅统计当前账号的模拟与回放波形，含回收站。永久清理不可撤销，不影响原始文件和设备实采。');
      add('h3','回收站 · '+data.trash.length+' 条');
      if(!data.trash.length)add('p','暂无待清理的记录。可先从“我的记录”移入回收站。');
      data.trash.forEach((r,i)=>{
        const title=({sim:'合成心电',real:'历史回放',flat:'平直干扰'})[r.kind];
        add('p',new Date(r.date).toLocaleString()+' · '+title+' · '+r.seconds+' 秒 · '+fmt(r.size));
        add('small','记录尾号 '+r.sid.slice(-8)+'  ');
        button('erase-'+i,'永久清理',()=>{
          if(confirm('永久清理尾号 '+r.sid.slice(-8)+' 的记录？清理后不能恢复。'))
            mutate('erase/'+r.sid+'?confirm='+r.sid,'已永久清理所选记录');
        });
      });
      return;
    }
    $('personal-title').textContent='我的模拟设备';
    if(!data.device){
      add('h3','绑定一台虚拟采集终端');
      add('p','绑定后可用合成信号体验定时测量和自动上传，也可选择历史回放。记录归入当前登录账号，模拟与实采分别统计。');
      button('bind-sim','绑定模拟设备',()=>mutate('bind/new','已绑定，可开始模拟测量'),true);
      return;
    }
    const {code,pending,linked}=data.device;
    add('h3',code);
    add('p',new Date(linked).toLocaleString()+' 绑定 · 仅当前账号可用');
    button('start-sim','开始模拟测量',()=>{dialog.close();HealthAssistant.openMeasurement(code)},true);
    if(pending){
      add('h3','绑定前的模拟记录 · 10 条待认领');
      add('p','最近 100 天有 10 条模拟记录，每条 1 分钟。认领后可查看波形和趋势，跳过后不再导入。');
      button('claim-sim','认领 10 条记录',()=>mutate('device/'+code+'/claim','已处理。可在日／月／年趋势中查看模拟记录。'));
      button('skip-sim','跳过',()=>{if(confirm('跳过本设备的历史记录？'))mutate('device/'+code+'/skip','已跳过')});
    }
    add('h3','更换与解绑');
    add('p','原记录保留在当前账号。旧设备将停止接收新记录，尚未认领的记录会失效。');
    for(const [id,label,path] of [['replace-sim','换一台设备','bind/'+code],['unlink-sim','解除绑定','device/'+code+'/unlink']]){
      button(id,label,()=>{if(confirm('确认'+label+'？已保存的记录将保留。'))mutate(path,'设备状态已更新')});
    }
  }
  async function refresh(){
    const ticket=++revision;
    try{
      const result=await request('personal');
      if(ticket!==revision||!current())return;
      data=result;
      $('personal-strip').hidden=false;
      $('virtual-name').textContent=data.device?'模拟设备 · '+data.device.code.slice(-6):'还没有模拟设备';
      $('virtual-state').textContent=data.device?(data.device.pending?'10 条合成记录待认领':'已绑定 · 自动保存'):'无需硬件，绑定后可模拟测量、认领历史记录和查看趋势。';
      $('virtual-manage').textContent=data.device?'设备管理':'绑定模拟设备';
      $('device-binding').textContent=data.device?'管理模拟设备':'绑定模拟设备';
      showActions();
      $('studio-storage').textContent='存储 · '+fmt(data.total);
      if(dialog.open)actions();
    }catch(e){
      if(!current()||ticket!==revision)return;
      if(e.connection?.kind==='paired'){
        if(dialog.open)feedback.textContent='设备状态暂未更新。';
        return;
      }
      feedback.textContent=e.message;$('virtual-state').textContent=e.message;$('personal-strip').hidden=false;
    }
  }
  async function mutate(path,message){
    if(busy)return;
    busy=true;actions();feedback.textContent=path.endsWith('/claim')?'正在计算 10 条记录的波形与心率…':'正在处理…';
    try{
      await request(path,'POST');
      if(!current())return;
      feedback.textContent=message;reloadList();
    }catch(e){if(current())feedback.textContent=e.message}
    finally{busy=false;if(current())await refresh()}
  }
  function show(name){
    view=name;feedback.textContent='';
    if(!dialog.open)dialog.showModal();
    if(data)actions();
    refresh();
  }
  const archive=$('archive-dialog'),message=$('archive-feedback');
  let ticket='',writing=false,sequence=0;
  function clearCode(){
    ticket='';
    for(const id of ['archive-code','archive-input'])$(id).value='';
    $('archive-history').checked=false;
    $('archive-name').textContent='';
    $('archive-check').hidden=$('archive-output').hidden=true;
  }
  function archiveStatus(info){
    $('archive-cloud').hidden=!info.cloud;
    $('archive-local').hidden=info.cloud;
    $('archive-revoke').hidden=!info.cloud&&!info.name;
    $('archive-retry').hidden=!info.linked||!info.pending;
    $('studio-archive').textContent=info.pending?'待归档 '+info.pending:'云端归档';
    $('archive-state').textContent=info.cloud?(info.linked?'电脑已兑换连接码，等待接收记录':'接收电脑模拟测量'):
      !info.name?'当前仅保存到电脑':(info.linked?'自动归档至 ':'需要重新连接 ')+info.name+
      ' · 已确认 '+info.sent+' 条 · 待归档 '+info.pending+' 条。'+
      (info.blocked?info.blocked+' 条存在冲突，请检查云端回收站、版本和电脑时间后重试。':'')+(info.message||'');
  }
  async function updateArchive(){
    if(writing||!current())return;
    const serial=++sequence;
    try{
      const info=await request('archive');
      if(current()&&serial===sequence)archiveStatus(info);
    }catch(e){if(current()&&archive.open&&serial===sequence)message.textContent=e.message}
  }
  async function changeArchive(action,payload){
    if(writing)return;
    writing=true;
    const serial=++sequence;
    const controls=archive.querySelectorAll('input,button:not(#archive-close)');
    controls.forEach(node=>node.disabled=true);
    message.textContent='正在处理…';
    try{
      const result=await request('archive/'+action,'POST',payload);
      if(!current()||serial!==sequence)return;
      clearCode();
      message.textContent='';
      if(action==='code'){
        $('archive-output').hidden=false;
        $('archive-code').value=result.code;
        message.textContent='点击连接码即可全选复制。';
      }else if(action==='preview'){
        ticket=result.ticket;
        $('archive-name').textContent='接收账号为 '+result.name+'，确认后自动归档新测量，并继续此前待传的记录。';
        $('archive-check').hidden=false;
      }else message.textContent=action==='confirm'?'已开启自动归档。':action==='retry'?'已安排重试。':'已断开，已保存的副本会保留。';
    }catch(e){if(current()&&serial===sequence)message.textContent=e.message}
    finally{
      writing=false;
      if(current()){controls.forEach(node=>node.disabled=false);updateArchive()}
    }
  }
  listen('studio-archive',()=>{message.textContent='';archive.showModal();updateArchive()});
  listen('archive-close',()=>archive.close());
  archive.addEventListener('close',()=>{sequence++;clearCode()},{signal:life.signal});
  listen('archive-code',()=>$('archive-code').select());
  listen('archive-issue',()=>changeArchive('code'));
  listen('archive-revoke',()=>changeArchive('revoke'));
  listen('archive-retry',()=>changeArchive('retry'));
  $('archive-input').addEventListener('input',()=>{ticket='';$('archive-check').hidden=true},{signal:life.signal});
  listen('archive-preview',()=>{
    const code=$('archive-input').value.trim();
    if(!/^[a-zA-Z0-9_-]{32}$/.test(code)){message.textContent='请输入完整的 32 位云端连接码。';return}
    changeArchive('preview',{code});
  });
  listen('archive-confirm',()=>{if(ticket)changeArchive('confirm',{ticket,history:$('archive-history').checked})});
  updateArchive();
  listen('virtual-manage',()=>show('device'));
  listen('studio-storage',()=>show('storage'));
  listen('personal-close',()=>dialog.close());
  refresh();
  const timer=setInterval(()=>{if(current()&&!document.hidden&&!dialog.open&&!busy&&$('studio-root').hidden){refresh();updateArchive()}},6000);
  return {refresh,sync,monitor,destroy(){clearInterval(timer);$('live-resume').hidden=true;revision++;sequence++;life.abort();archive.close();clearCode();
    for(const node of archive.querySelectorAll('input,button'))node.disabled=false;
    $('archive-state').textContent=message.textContent='';
    $('archive-cloud').hidden=$('archive-local').hidden=true;
    $('studio-archive').textContent='云端归档';dialog.close();$('personal-content').replaceChildren();
    for(const id of ['virtual-name','virtual-state','studio-storage','personal-feedback'])$(id).textContent='';
    $('health-measure-open').hidden=false;data=null;}};
}
