'use strict';
var HealthAssistant=(()=>{
  const core=ECGHealth, native=document.documentElement.dataset.nativeApp==='android';
  const settingsKey='ecg-health-preferences-v1', accountKey='ecg-health-account-v1';
  let prefs=core.preferences(), period='month', trend=null, revision=0, pendingCredentials=null;
  let tasks=[], taskBusy=false, startBusy=false, pendingRequest=null, autoReport=null, support=false, timer=null, lastRefresh=0;
  let deviceRevision=0, devices=[], quickBusy=false;
  function updateShortcut(){
    const button=$('quick-sim');
    if(button)button.textContent='开始模拟 · '+prefs.duration/60+' 分钟';
  }
  async function quickStart(code){
    if(!state.ready || !state.personal || !support || startBusy || quickBusy)return;
    if(!code || pendingRequest)return openMeasurement(code);
    const epoch=state.epoch;
    quickBusy=true;
    $('quick-sim').disabled=true;
    try{
      const payload=await(await api('/api/devices')).json();
      if(!current(epoch)||$('measurement-dialog').open||!$('live-resume').hidden||!$('studio-root').hidden)return;
      if(!core.canQuickStart(payload.devices||[],code))return await openMeasurement(code);
      await submitMeasurement({device_id:code,duration_s:prefs.duration,request_key:crypto.randomUUID(),simulation:'sim'},true);
    }catch{
      if(current(epoch))await openMeasurement(code);
    }finally{
      if(current(epoch)){quickBusy=false;$('quick-sim').disabled=false;}
    }
  }
  try{prefs=core.preferences(JSON.parse(localStorage.getItem(settingsKey)||'{}'));}catch(_){}
  const setText=(id,value)=>{$(id).textContent=value;};
  const save=(key,value)=>{try{if(value===null)localStorage.removeItem(key);else localStorage.setItem(key,JSON.stringify(value));return true;}catch(_){return false;}};
  const current=(epoch)=>state.ready&&epoch===state.epoch;
  function apply(){document.documentElement.dataset.healthText=prefs.textSize;document.documentElement.dataset.healthContrast=prefs.contrast;}
  function loginShown(){
    try{const remembered=JSON.parse(localStorage.getItem(accountKey)||'null');if(remembered?.username){$('username').value=remembered.username;$('remember-account').checked=true;}}catch(_){}
    if(native)location.href='ecg-credentials://load';
  }
  function restoreLogin(value){
    if(state.ready||$('login-panel').hidden||!value||typeof value.username!=='string'||typeof value.password!=='string')return;
    $('username').value=value.username;$('password').value=value.password;$('remember-account').checked=true;$('remember-password').checked=true;
    setText('remember-feedback','已填入此手机安全保存的账号，请点击登录。');
  }
  async function loginSuccess(values){
    save(accountKey,$('remember-account').checked?{username:state.user?.username||values.username}:null);
    if(!$('remember-password').checked){pendingCredentials=null;if(native)location.href='ecg-credentials://clear';return;}
    if(native){pendingCredentials={username:state.user.username,password:values.password,userId:state.user.id};location.href='ecg-credentials://save';}
    else if(window.PasswordCredential&&navigator.credentials?.store){
      try{await navigator.credentials.store(new PasswordCredential({id:values.username,password:values.password}));}
      catch(_){notice('登录成功；密码未保存，可使用浏览器的密码管理器。');}
    }else notice('登录成功；请在浏览器密码管理器中保存密码，此浏览器不支持应用主动保存。');
  }
  function consumeCredentials(){const value=pendingCredentials;pendingCredentials=null;return value;}
  function forget(){save(accountKey,null);pendingCredentials=null;$('username').value='';$('password').value='';$('remember-account').checked=false;$('remember-password').checked=false;if(native)location.href='ecg-credentials://clear';setText('preferences-feedback',native?'已请求清除此手机保存的账号密码。':'已清除记住的账号；浏览器保存的密码请在浏览器密码管理器删除。');}
  function clear(){quickBusy=false;if($('quick-sim'))$('quick-sim').disabled=false;revision++;deviceRevision++;devices=[];trend=null;tasks=[];taskBusy=false;startBusy=false;pendingRequest=null;autoReport=null;support=false;pendingCredentials=null;clearInterval(timer);timer=null;$('health-chart').replaceChildren();$('trend-table-body').replaceChildren();$('measurement-tasks').replaceChildren();$('measurement-device').replaceChildren();measurementControls();for(const id of ['trend-total','trend-duration'])setText(id,'—');}
  async function ready(){
    const epoch=state.epoch;
    try{const response=await fetch('/health',{cache:'no-store'});if(!response.ok)throw new Error('服务状态未读取成功');const health=await response.json();if(!current(epoch))return;support=health.health_assistant_version>=1;}
    catch(_){if(!current(epoch))return;support=false;}
    measurementControls();updateShortcut();clearInterval(timer);
    setText('health-capability',typeof state!=='undefined' && state.studio?'手机和电脑可同步查看测量进度与报告。模拟与实采分别统计。':support?'选择时长，连接设备，完成一次有记录的测量。':'新版趋势与手机发起测量需要更新云端和采集终端。历史记录仍可查看。');
    if(support)loadTasks();
    timer=setInterval(()=>{if(!current(epoch)||document.hidden)return;if(state.studio||$('measurement-dialog').open)loadTasks();if(Date.now()-lastRefresh>prefs.refreshSeconds*1000){lastRefresh=Date.now();if($('trends-dialog').open)loadTrends();}},3000);
  }
  async function loadTrends(){
    const epoch=state.epoch,ticket=++revision,anchor=$('trend-anchor').value;
    if(!support){setText('trends-feedback','服务器尚未提供趋势统计接口，请更新云端后使用。');return;}
    if(!/^\d{4}-\d{2}-\d{2}$/.test(anchor)){setText('trends-feedback','请选择有效日期。');return;}
    setText('trends-feedback','正在读取趋势…');
    try{
      const offset=-new Date(anchor+'T12:00:00').getTimezoneOffset();
      const demo=state.studio&&$('trend-source').value==='demo';
      const payload=await(await api((demo?'/api/studio/trends?':'/api/records/trends?')+new URLSearchParams({period,anchor,utc_offset_minutes:offset}))).json();
      if(!current(epoch)||ticket!==revision)return;trend=payload;paintTrend();
      setText('trends-feedback',payload.note+' 时区 UTC'+(offset>=0?'+':'')+(offset/60)+'。');
    }catch(e){if(current(epoch)&&ticket===revision){trend=null;$('health-chart').replaceChildren();$('trend-table-body').replaceChildren();setText('trend-total','—');setText('trend-duration','—');setText('trends-feedback','统计未读取成功：'+e.message);}}
  }
  function svg(tag,attributes={},label){const node=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v]of Object.entries(attributes))node.setAttribute(k,String(v));if(label!==undefined)node.textContent=label;return node;}
  function paintTrend(){
    if(!trend)return;const metric=$('trend-metric').value,values=core.series(trend.buckets,metric),chart=$('health-chart'),width=Math.max(280,chart.clientWidth||620),points=core.points(values,width);chart.replaceChildren();chart.setAttribute('viewBox','0 0 '+width+' 195');
    setText('trend-total',String(trend.total_records));setText('trend-duration',(trend.total_duration_s/60).toFixed(1)+' 分钟');
    const label=metric==='hr'?'平均心率（次/分）':metric==='duration'?'记录时长（分钟）':'测量次数';
    chart.setAttribute('aria-label',label+'趋势；精确数值见下方数据表');chart.append(svg('title',{},label),svg('line',{x1:30,y1:165,x2:width-10,y2:165,stroke:'#b9cec2'}));
    const max=Math.max(1,...values.filter(Number.isFinite));chart.append(svg('text',{x:4,y:22,fill:'#577064','font-size':12},Number(max.toFixed(1))));
    let segment=[];const flush=()=>{if(segment.length>1)chart.append(svg('polyline',{points:segment.join(' '),fill:'none',stroke:'#087f71','stroke-width':2.5}));segment=[];};
    points.forEach((p,i)=>{
      if(!p){flush();return;}
      if(metric==='hr'){segment.push(p.x+','+p.y);chart.append(svg('circle',{cx:p.x,cy:p.y,r:3,fill:'#087f71'}));}
      else {const barWidth=Math.min(18,(width-50)/points.length*.65);chart.append(svg('rect',{x:p.x-barWidth/2,y:p.y,width:barWidth,height:Math.max(0,165-p.y),rx:3,fill:'#299782'}));}
      if(i===0||i===points.length-1||i%Math.ceil(points.length/6)===0)chart.append(svg('text',{x:p.x,y:185,'text-anchor':'middle',fill:'#577064','font-size':11},trend.buckets[i].label));
    });flush();
    if(metric==='hr'&&!values.some(Number.isFinite))chart.append(svg('text',{x:width/2,y:94,'text-anchor':'middle',fill:'#577064','font-size':15},'暂无可信心率数据'));
    const body=$('trend-table-body');body.replaceChildren();for(const b of trend.buckets){const tr=document.createElement('tr');for(const value of [b.label,b.records,(b.duration_s/60).toFixed(1),b.hr_mean??'暂无']){const td=document.createElement('td');td.textContent=String(value);tr.append(td);}body.append(tr);}
  }
  function measurementControls(){
    const locked=!!pendingRequest||startBusy;
    $('measurement-device').disabled=locked;$('measurement-duration').disabled=locked;
    const selected=devices.find(d=>d.device_id===$('measurement-device').value);
    const simulated=!!selected?.simulated;
    if($('sim-source-label')){
      $('sim-source-label').hidden=!simulated;
      $('sim-source').disabled=locked;
      setText('measurement-confirm-label',simulated?'确认使用合成信号，结果不计入实采统计。':'我已在设备旁，电极已贴好，本次记录归入我的账号。');
      setText('measure-instructions',simulated?'手机和电脑同步显示，任一端均可提前结束。':'贴好电极，确认采集终端已连接。测量时保持静止。');
    }
    $('measurement-start').disabled=startBusy||!support||(!pendingRequest&&(!selected||!core.readiness(selected).ready));
    $('measurement-start').textContent=pendingRequest?'确认原测量请求':'开始测量';
  }
  async function openMeasurement(preferred){
    if(!$('measurement-dialog').open){$('measurement-dialog').showModal();$('measurement-duration').value=String(pendingRequest?.duration_s||prefs.duration);$('measurement-confirm').checked=false;}
    await loadDevices();
    if(typeof preferred==='string'&&devices.some(d=>d.device_id===preferred)){
      $('measurement-device').value=preferred;$('measurement-device').onchange();
    }
  }
  async function loadDevices(){
    const epoch=state.epoch,ticket=++deviceRevision,select=$('measurement-device'),previous=select.value;
    const visible=()=>current(epoch)&&ticket===deviceRevision&&$('measurement-dialog').open;
    if($('setup-device'))$('setup-device').hidden=true;
    devices=[];select.replaceChildren();measurementControls();setText('measurement-feedback','正在读取设备…');
    try{
      const payload=await(await api('/api/devices')).json();if(!visible())return;devices=payload.devices||[];
      for(const d of devices){const status=core.readiness(d),opt=document.createElement('option');opt.value=d.device_id;opt.textContent=(d.name||d.device_id)+' · '+status.label;opt.disabled=!status.ready;select.append(opt);}
      const ready=d=>core.readiness(d).ready;
      const available=devices.find(d=>d.device_id===previous&&ready(d))||devices.find(d=>!d.simulated&&ready(d))||devices.find(ready);
      const canBind=state.studio&&!devices.some(d=>d.simulated)&&!pendingRequest;
      if($('setup-device'))$('setup-device').hidden=!canBind;
      select.value=pendingRequest?.device_id||available?.device_id||'';
      setText('measurement-feedback',pendingRequest?'上次请求结果未确认。设备和时长已保留，请确认原请求，避免重复测量。':canBind&&!available?'没有可用的采集终端。可先绑定模拟设备，测量结果将单独标明。':!devices.length?'此账号没有获授权的设备，请联系管理员分配设备。':available?core.readiness(available).hint:[...new Set(devices.map(d=>core.readiness(d).hint))].join(' '));
    }catch(e){if(visible())setText('measurement-feedback','设备读取失败：'+e.message+'。请检查网络后刷新。');}
    if(visible()){measurementControls();loadTasks();}
  }
  async function startMeasurement(event){
    event.preventDefault();if(startBusy||!support)return;const selected=devices.find(d=>d.device_id===$('measurement-device').value);
    if(!$('measurement-confirm').checked||(!pendingRequest&&(!selected||!core.readiness(selected).ready))){setText('measurement-feedback','请先选择可用设备并确认测量准备。');return;}
    return submitMeasurement(pendingRequest||{device_id:$('measurement-device').value,duration_s:Number($('measurement-duration').value),request_key:crypto.randomUUID(),...(selected?.simulated?{simulation:$('sim-source').value}:{})});
  }
  async function submitMeasurement(request,quick=false){
    if(startBusy)return;
    const epoch=state.epoch;
    startBusy=true;pendingRequest=request;measurementControls();
    try{const task=await jsonRequest('/api/measurements','POST',{...pendingRequest});if(!current(epoch))return;autoReport=task.id;const kind=pendingRequest.simulation;pendingRequest=null;
      if(kind&&state.personal){
        $('measurement-dialog').close();autoReport=null;
        state.personal.monitor({...task,simulation:kind});
      }
      setText('measurement-feedback','请求已确认。请查看下方终端状态；计时由终端执行。');await loadTasks();}
    catch(e){if(current(epoch)){const rejected=[400,403,404,409,422].includes(e.status);if(rejected)pendingRequest=null;
      if(quick){
        $('sim-source').value='sim';
        await openMeasurement(request.device_id);
        if(!current(epoch))return;
      }
      setText('measurement-feedback',rejected?'请求未接受：'+e.message+'。请检查设备并刷新后重试。':'发起测量未确认：'+e.message+'。请确认原请求；重试保持原设备、时长和请求编号。');}}
    finally{if(current(epoch)){startBusy=false;measurementControls();}}
  }
  async function loadTasks(){
    if(taskBusy||!support||!state.ready)return;const epoch=state.epoch;taskBusy=true;
    try{const payload=await(await api('/api/measurements')).json();if(!current(epoch))return;tasks=payload.measurements;state.personal?.sync(tasks);paintTasks();const completed=tasks.find(t=>t.id===autoReport&&t.status==='completed');if(completed&&$('measurement-dialog').open){autoReport=null;openTaskReport(completed);}}
    catch(e){if(current(epoch)&&$('measurement-dialog').open)setText('measurement-feedback','测量状态暂未更新：'+e.message+'；已开始的采集仍由终端计时。');}
    finally{if(current(epoch))taskBusy=false;}
  }
  function paintTasks(){
    const parent=$('measurement-tasks');parent.replaceChildren();const names={queued:'等待终端',accepted:'准备采集',recording:'正在测量',uploading:'正在上传记录',completed:'记录已上传',failed:'需要检查',expired:'请求已过期'};
    for(const task of tasks){const card=document.createElement('article');card.className='measurement-task';const title=document.createElement('h3');title.textContent=task.duration_s/60+' 分钟 · '+(names[task.status]||task.status);const message=document.createElement('p');message.textContent=task.message;card.append(title,message);if(task.status==='recording'){const bar=document.createElement('progress');bar.removeAttribute('value');bar.setAttribute('aria-label','终端正在按选定时长采集');card.append(bar);}if(['accepted','recording'].includes(task.status)){
        if(task.simulation){
          const show=document.createElement('button');show.className='button secondary';show.textContent='同步波形';
          show.onclick=()=>{$('measurement-dialog').close();state.personal?.monitor(task)};card.append(show);
        }
        const end=document.createElement('button');end.className='button secondary';end.disabled=!!task.stop_requested;
        end.textContent=task.stop_requested?'正在结束…':'提前结束';
        end.onclick=async()=>{end.disabled=true;try{await api('/api/measurements/'+task.id+'/stop',{method:'POST'});await loadTasks()}catch(e){if(state.ready)setText('measurement-feedback',e.message)}};
        card.append(end);
      }
      if(task.status==='completed'&&task.session_id){const button=document.createElement('button');button.className='button secondary';button.textContent='查看测量报告';button.onclick=()=>openTaskReport(task);card.append(button);}parent.append(card);}
  }
  async function openTaskReport(task){
    if(task.simulation&&state.studio){$('measurement-dialog').close();openStudio(task.session_id);return;}
    const epoch=state.epoch;setText('measurement-feedback','记录已上传，正在提交分析并打开报告；分析状态以报告页面为准。');
    try{
      // Each task type is independently deduplicated by the server; failures stay visible in the report.
      await Promise.allSettled(['analysis-jobs','physiology-jobs'].map(kind=>api('/api/sessions/'+encodeURIComponent(task.session_id)+'/'+kind,{method:'POST'})));
      if(!current(epoch))return;selectSession(task.session_id);renderList();MobileUI.show('results',{load:false});
      await Promise.all([loadWave(),loadAnalysis()]);if(!current(epoch)||state.selected!==task.session_id)return;
      if(state.wave?.session?.session_id!==task.session_id)throw new Error('记录未读取成功，请重试');
      $('measurement-dialog').close();UserExperience.openReport();
    }catch(e){if(current(epoch))setText('measurement-feedback','报告暂未打开：'+e.message);}
  }
  function openPreferences(){for(const [key,id]of Object.entries({textSize:'preference-text',contrast:'preference-contrast',refreshSeconds:'preference-refresh',duration:'preference-duration'}))$(id).value=String(prefs[key]);setText('preferences-feedback','设置仅保存在此设备，不影响账号和云端记录。');$('preferences-dialog').showModal();}
  $('health-trends-open').onclick=()=>{$('trends-dialog').showModal();loadTrends();};$('health-measure-open').onclick=openMeasurement;$('app-preferences').onclick=openPreferences;
  for(const name of ['trends','measurement','preferences'])$(name+'-close').onclick=()=>$(name+'-dialog').close();
  for(const button of document.querySelectorAll('[data-trend-period]'))button.onclick=()=>{period=button.dataset.trendPeriod;for(const b of document.querySelectorAll('[data-trend-period]'))b.setAttribute('aria-pressed',String(b===button));loadTrends();};
  if($('trend-source'))$('trend-source').onchange=()=>{trend=null;$('health-chart').replaceChildren();$('trend-table-body').replaceChildren();for(const id of ['trend-duration','trend-total'])setText(id,'—');loadTrends()};
  $('trend-anchor').value=core.day();$('trend-anchor').onchange=loadTrends;$('trend-metric').onchange=paintTrend;$('trends-refresh').onclick=loadTrends;
  $('measurement-form').onsubmit=startMeasurement;$('measurement-reload').onclick=loadDevices;
  $('measurement-dialog').addEventListener('close',()=>{deviceRevision++;});
  $('measurement-device').onchange=()=>{if(!pendingRequest)$('measurement-confirm').checked=false;measurementControls();const selected=devices.find(d=>d.device_id===$('measurement-device').value);if(selected&&!pendingRequest)setText('measurement-feedback',core.readiness(selected).hint);};
  $('preferences-form').onsubmit=event=>{event.preventDefault();prefs=core.preferences({textSize:$('preference-text').value,contrast:$('preference-contrast').value,refreshSeconds:$('preference-refresh').value,duration:$('preference-duration').value});apply();updateShortcut();setText('preferences-feedback',save(settingsKey,prefs)?'设置已保存。':'设置已应用，但此设备不允许保存，下次打开将恢复默认。');};
  $('forget-login').onclick=forget;
  $('remember-password').onchange=()=>{if($('remember-password').checked)$('remember-account').checked=true;};
  $('remember-account').onchange=()=>{if(!$('remember-account').checked){$('remember-password').checked=false;save(accountKey,null);if(native)location.href='ecg-credentials://clear';}};
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&state.ready&&support){loadTasks();if($('measurement-dialog').open)loadDevices();}});
  apply();if(!$('login-panel').hidden)loginShown();if(state.ready)ready();
  return {clear,ready,openMeasurement,quickStart,updateShortcut,loadTasks,loginShown,loginSuccess,restoreLogin,consumeCredentials,forget,openPreferences};
})();
