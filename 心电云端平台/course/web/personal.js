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
  function sync(tasks){
    if(!current())return;
    const next=tasks.find(t=>t.simulation&&['queued','accepted','recording','uploading'].includes(t.status));
    if(active&&!next)refresh();
    active=next;
    $('live-resume').hidden=!active;
    $('health-measure-open').hidden=!!active;
    $('device-measure').textContent=active?'查看同步波形':'发起测量';
    if(active)$('live-resume').textContent='查看同步波形 · '+active.duration_s/60+' 分钟';
    if(active&&active.id!==seen&&window.innerWidth>=900&&!document.hidden&&!document.querySelector('dialog[open]')&&
       !$('workspace-shell').hidden&&!document.querySelector('input:focus,textarea:focus,select:focus'))monitor(active);
  }
  listen('live-resume',()=>monitor(active));
  const fmt=bytes=>bytes>=1048576?(bytes/1048576).toFixed(2)+' MB':(bytes/1024).toFixed(1)+' KB';
  const request=async(path,method='GET')=>{
    if(!current())throw Error('登录已变化');
    const response=await api('/api/studio/'+path,{method,timeoutMs:90000});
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
      $('personal-title').textContent='演示记录存储';
      add('h3',data.count+' 条记录 · '+fmt(data.total));
      add('p','仅统计当前账号的演示波形数据块，含回收站。永久清理不可撤销，不影响原始案例和设备实采。');
      add('h3','回收站 · '+data.trash.length+' 条');
      if(!data.trash.length)add('p','暂无待清理的演示记录。可先从“我的记录”移入回收站。');
      data.trash.forEach((r,i)=>{
        const title=({sim:'合成心电',real:'历史回放',flat:'平直干扰'})[r.kind];
        add('p',new Date(r.date).toLocaleString()+' · '+title+' · '+r.seconds+' 秒 · '+fmt(r.size));
        add('small','记录尾号 '+r.sid.slice(-8)+'  ');
        button('erase-'+i,'永久清理',()=>{
          if(confirm('永久清理尾号 '+r.sid.slice(-8)+' 的演示数据？清理后不能恢复。'))
            mutate('erase/'+r.sid+'?confirm='+r.sid,'已永久清理所选记录');
        });
      });
      return;
    }
    $('personal-title').textContent='我的模拟设备';
    if(!data.device){
      add('h3','绑定一台虚拟采集终端');
      add('p','绑定后可用合成信号体验定时测量和自动上传，也可选择历史回放。记录归入当前登录账号，演示数据单独统计。');
      button('bind-sim','绑定模拟设备',()=>mutate('bind/new','已绑定，可开始模拟测量'),true);
      return;
    }
    const {code,pending,linked}=data.device;
    add('h3',code);
    add('p',new Date(linked).toLocaleString()+' 绑定 · 仅当前账号可用');
    button('start-sim','开始模拟测量',()=>{dialog.close();HealthAssistant.openMeasurement(code)},true);
    if(pending){
      add('h3','绑定前的模拟记录 · 10 条待认领');
      add('p','本设备提供 10 段一分钟合成示例，日期分布在最近 100 天。认领后可查看波形和演示趋势，跳过后不再导入。');
      button('claim-sim','认领 10 条示例',()=>mutate('device/'+code+'/claim','已处理。可在日／月／年趋势中查看演示记录。'));
      button('skip-sim','跳过',()=>{if(confirm('跳过本设备的示例？'))mutate('device/'+code+'/skip','已跳过')});
    }
    add('h3','更换与解绑');
    add('p','原记录保留在当前账号。旧设备将停止接收新记录，尚未认领的示例会失效。');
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
      $('virtual-name').textContent=data.device?'模拟终端 · '+data.device.code:'还没有模拟设备';
      $('virtual-state').textContent=data.device?(data.device.pending?'10 条合成记录待认领':'已绑定 · 测量结束自动保存到当前账号'):'无需硬件，绑定后可模拟测量、认领示例和查看趋势。';
      $('virtual-manage').textContent=data.device?'设备管理':'绑定模拟设备';
      $('device-binding').textContent=data.device?'管理模拟设备':'绑定模拟设备';
      $('health-measure-open').hidden=!!active;
      $('studio-storage').textContent='存储 · '+fmt(data.total);
      if(dialog.open)actions();
    }catch(e){if(current()&&ticket===revision){feedback.textContent=e.message;$('virtual-state').textContent=e.message;$('personal-strip').hidden=false;}}
  }
  async function mutate(path,message){
    if(busy)return;
    busy=true;actions();feedback.textContent=path.endsWith('/claim')?'正在计算 10 条示例的波形与心率…':'正在处理…';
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
  listen('virtual-manage',()=>show('device'));
  listen('studio-storage',()=>show('storage'));
  listen('personal-close',()=>dialog.close());
  refresh();
  const timer=setInterval(()=>{if(current()&&!document.hidden&&!dialog.open&&!busy&&$('studio-root').hidden)refresh()},6000);
  return {refresh,sync,monitor,destroy(){clearInterval(timer);$('live-resume').hidden=true;revision++;life.abort();dialog.close();$('personal-content').replaceChildren();
    for(const id of ['virtual-name','virtual-state','studio-storage','personal-feedback'])$(id).textContent='';
    $('health-measure-open').hidden=false;data=null;}};
}
