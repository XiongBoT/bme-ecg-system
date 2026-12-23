'use strict';
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ECGHealth=api;})(globalThis,()=>{
  const defaults={textSize:'standard',contrast:'standard',refreshSeconds:30,duration:60};
  function preferences(value={}){return {
    textSize:value.textSize==='large'?'large':'standard',contrast:value.contrast==='high'?'high':'standard',
    refreshSeconds:[15,30,60].includes(Number(value.refreshSeconds))?Number(value.refreshSeconds):30,
    duration:[60,180,300].includes(Number(value.duration))?Number(value.duration):60};}
  function day(date=new Date()){return date.getFullYear()+'-'+String(date.getMonth()+1).padStart(2,'0')+'-'+String(date.getDate()).padStart(2,'0');}
  function series(buckets,metric){return buckets.map(b=>metric==='hr'?b.hr_mean:metric==='duration'?b.duration_s/60:b.records);}
  function points(values,width=620,height=190){const finite=values.filter(v=>Number.isFinite(v));const max=Math.max(1,...finite);return values.map((v,i)=>Number.isFinite(v)?{x:34+(i+.5)*(width-50)/values.length,y:height-25-v/max*(height-45),value:v}:null);}
  function readiness(device){
    if(!device.active)return {ready:false,label:'已停用',hint:'请联系管理员启用设备。'};
    if(device.connection!=='online')return {ready:false,label:device.connection==='unknown'?'尚未连接':'离线',hint:'请检查终端电源和网络，等待设备上线。'};
    if(device.state!=='standby')return {ready:false,label:'忙碌中',hint:'设备正在处理任务，请等待结束后刷新。'};
    if(!device.remote_ready)return {ready:false,label:'尚未准备好',hint:'请在终端选择真实采集串口；旧版终端需先更新。'};
    return {ready:true,label:'可测量',hint:device.simulated?'模拟测量开始后，手机与电脑可同步查看。':'请确认电极贴好并选择测量时长。'};
  }
  function canQuickStart(devices,code){
    const d=devices[0];
    return !!code && devices.length===1 && d.simulated===true && d.device_id===code && readiness(d).ready;
  }
  function todaySummary(items){
    const done=items.filter(p=>p.completed||p.today_completed);
    const next=items.find(p=>!p.completed&&!p.today_completed);
    return {count:items.length?done.length+' / '+items.length:'添加计划',
      title:next?.title||(items.length?'今天的计划已完成':'从一个小习惯开始')};
  }
  function overview(parent,plans){
    function add(el,tag,cls,text){
      const node=document.createElement(tag);node.className=cls;node.textContent=text||'';el.append(node);return node;
    }
    const box=add(parent,'section','daily-summary');
    const last=add(box,'button','last-check');
    const title=add(last,'span','daily-label','最近一次');
    const value=add(last,'strong','daily-value');
    const meta=add(last,'span','daily-hint');
    const plan=add(box,'button','daily-plan');
    const count=add(plan,'span','daily-label','今日计划');
    const task=add(plan,'strong','daily-title','查看今日安排');
    const diary=add(plan,'span','daily-hint','打开计划 ›');
    plan.onclick=plans;
    function recent(record){
      last.disabled=!record?.open;
      last.onclick=record?.open||null;
      title.textContent=record?'最近一次 · '+record.source:'心电记录';
      if(!record){
        value.textContent='准备好就可以开始';
        meta.textContent='测量后在这里查看报告';
        return;
      }
      value.textContent=Number.isFinite(record.rate)?Math.round(record.rate)+' 次/分':record.seconds+' 秒';
      meta.textContent=record.date+(record.open?'  ·  查看报告 ›':'');
    }
    recent(null);
    function update(items){
      const data=todaySummary(items);
      count.textContent=items.length?'今日计划 · '+data.count:'今日计划';
      task.textContent=data.title;
      diary.textContent=items.length?'查看和打卡 ›':'去添加 ›';
    }
    return {box,recent,update,reset(){
      recent(null);count.textContent='今日计划';task.textContent='查看今日安排';diary.textContent='打开计划 ›';
    }};
  }
  return {defaults,preferences,day,series,points,readiness,canQuickStart,todaySummary,overview};
});
