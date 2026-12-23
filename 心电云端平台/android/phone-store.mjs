// Local writes never depend on network access. Only the opt-in outbox below
// can send selected fields to the native account-checked transport.
const bytes=new TextEncoder();
const random=n=>crypto.getRandomValues(new Uint8Array(n));
const binary=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
function base64(buffer){
  const a=new Uint8Array(buffer),parts=[];
  for(let i=0;i<a.length;i+=16384)parts.push(String.fromCharCode(...a.subarray(i,i+16384)));
  return btoa(parts.join(''));
}
// The WebView can defer flushing localStorage until the app enters the
// background. Only acknowledge a save after the IndexedDB transaction commits.
export function profileStorage(){
  const opened=new Promise((resolve,reject)=>{
    const request=indexedDB.open('ecg-phone',1);
    request.onupgradeneeded=()=>request.result.createObjectStore('profiles');
    request.onsuccess=()=>resolve(request.result);
    request.onerror=()=>reject(Error('无法打开本机档案，请检查可用空间'));
  });
  async function transaction(mode,operation){
    const db=await opened;
    return new Promise((resolve,reject)=>{
      const tx=db.transaction('profiles',mode,{durability:'strict'});
      const request=operation(tx.objectStore('profiles'));
      tx.oncomplete=()=>resolve(request.result);
      tx.onabort=()=>reject(tx.error||Error('本机保存未完成'));
    });
  }
  return {
    async getItem(slot){
      const value=await transaction('readonly',store=>store.get(slot));
      return value??localStorage.getItem(slot);
    },
    setItem:(slot,value)=>transaction('readwrite',store=>store.put(value,slot))
  };
}
export async function unlock(disk,name,password,create=false){
  if(!name.trim()||password.length<8)throw Error('请输入名称和至少 8 位密码');
  const subtle=crypto.subtle;
  const slot='phone.v1.'+base64(await subtle.digest('SHA-256',bytes.encode(name.trim())));
  const saved=JSON.parse((await disk.getItem(slot))??'null');
  if(create&&saved)throw Error('此名称已有档案，请解锁');
  if(!create&&!saved)throw Error('未找到本机档案，请检查名称');
  const salt=saved?binary(saved.salt):random(16);
  const raw=await subtle.importKey('raw',bytes.encode(password),'PBKDF2',false,['deriveKey']);
  const key=await subtle.deriveKey({name:'PBKDF2',salt,iterations:600000,hash:'SHA-256'},
    raw,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);
  const params=iv=>({name:'AES-GCM',iv,additionalData:bytes.encode(slot)});
  let state={plans:[],journals:{},records:[],posts:[]},queue=Promise.resolve(),changed;
  if(saved){
    const plain=await subtle.decrypt(params(binary(saved.iv)),key,binary(saved.data));
    state=JSON.parse(new TextDecoder().decode(plain));
  }
  const change=(fn,notify=true)=>{
    const pending=queue.then(async()=>{
      const next=JSON.parse(JSON.stringify(state));
      const result=fn(next);
      const iv=random(12);
      const data=await subtle.encrypt(params(iv),key,bytes.encode(JSON.stringify(next)));
      await disk.setItem(slot,JSON.stringify({salt:base64(salt),iv:base64(iv),data:base64(data)}));
      state=next;
      if(notify&&changed)changed();
      return result;
    });
    queue=pending.catch(()=>{});
    return pending;
  };
  if(create)await change(()=>{});
  return {change,onChange(fn){changed=fn},get state(){return state}};
}

// The encrypted archive is the outbox. Keep a receipt for the exact version
// sent, not for a later edit that may have completed while the request ran.
function documents(state){
  const entries=[];
  for(const {id,kind,stamp,ticks,planned,fingerprint,trash} of state.records){
    if(!trash&&['sim','flat'].includes(kind))
      entries.push({type:'ecg',id,kind,stamp,ticks,planned,fingerprint});
  }
  for(const [day,{sleep_minutes,activity_minutes,mood,symptom_tags,note}] of Object.entries(state.journals))
    entries.push({type:'journal',day,entry:{sleep_minutes,activity_minutes,mood,symptom_tags,note}});
  for(const {id,title,template_key,reminder_enabled,reminder_time,active,weekdays,history,checks} of state.plans)
    entries.push({type:'plan',id,title,template_key,reminder_enabled,reminder_time,active,weekdays,history,checks});
  return entries;
}
export function phoneSync(vault,send){
  let running,epoch=0;
  const binding=()=>vault.state.sync;
  const pending=()=>{
    const account=binding();
    if(!account)return [];
    return documents(vault.state).map(item=>{
      const key=item.type+':'+(item.id||item.day),receipt=account.receipts[key];
      const body=JSON.stringify(item);
      // A legacy mutable receipt did not record later in-flight requests.
      const recheck=item.type!=='ecg'&&receipt?.body===body&&!receipt.confirmed;
      return {item,key,body,receipt,recheck};
    }).filter(({body,receipt,recheck})=>recheck||receipt?.attempt||receipt?.conflict||body!==receipt?.body);
  };
  const conflicts=()=>pending().filter(row=>row.body===row.receipt?.conflict);
  async function enable({owner,profile,username}){
    if(!owner||!profile||!username)throw Error('请先登录云端工作台');
    ++epoch;
    await vault.change(s=>{
      if(s.sync&&(s.sync.owner!==owner||s.sync.profile!==profile))
        throw Error('此档案已绑定其他账号或生活档案，请切回原账号，或新建本机档案。');
      s.sync={owner,profile,username,receipts:s.sync?.receipts||{},active:true};
    });
  }
  async function pause(){
    ++epoch;
    await vault.change(s=>{if(s.sync)s.sync.active=false});
  }
  async function drain(){
    const account=binding(),start=epoch;
    if(!account?.active)return;
    const active=()=>epoch===start&&binding()?.active;
    const post=(item,base)=>send({owner:account.owner,profile:account.profile,item,base});
    for(const row of pending()){
      if(!active())return;
      const {key,item,body,receipt,recheck}=row;
      if(receipt?.conflict===body)continue;
      const current=()=>pending().some(r=>r.key===key&&r.body===body);
      if(!current())continue;
      let base=receipt?.revision??null;
      // A timeout can hide a successful commit. Only compare the old content,
      // never replay a superseded edit as a write.
      if(receipt?.attempt&&receipt.attempt!==body){
        try{
          const {revision}=await post(JSON.parse(receipt.attempt),'verify-only');
          if(!revision)return 503;
          base=revision;
        }catch(e){
          if(![409,422].includes(e.status))return e.status||503;
        }
        if(!active())return;
        if(!current())continue;
      }
      // Keep the in-flight version in the encrypted vault before sending.
      // Immutable ECG records already have a stable idempotency key.
      if(!recheck&&item.type!=='ecg'&&receipt?.attempt!==body){
        try{
          await vault.change(s=>{s.sync.receipts[key]={revision:base,attempt:body}},false);
        }catch{return 507}
        if(!active())return;
        if(!current())continue;
      }
      let next;
      try{
        const {revision}=await post(item,recheck?'verify-only':base);
        if(!revision)throw Error('未收到同步确认');
        next={body,revision,confirmed:true};
      }catch(e){
        if(![409,422].includes(e.status))return e.status||503;
        next={revision:base,conflict:body};
      }
      try{
        await vault.change(s=>{s.sync.receipts[key]=next});
      }catch{return 507}
    }
  }
  function flush(){
    if(!running)running=drain().finally(()=>{running=null});
    return running;
  }
  return {enable,pause,flush,conflicts,pending:()=>pending().length};
}

export function formatRate(rate){
  return Number.isFinite(rate)?rate.toFixed(1)+' 次/分':'—';
}

function intervalChanges(seen){
  let pairs=0,changes=0;
  for(let i=1;i<seen.length;i++){
    const a=seen[i-1].rr,b=seen[i].rr;
    if(!(a>0&&b>0))continue;
    pairs++;
    if(Math.abs(a-b)>50)changes++;
  }
  return {pairs,changes};
}

export function summary(clip,ticks){
  const end=ticks*36,seen=clip.peaks.filter(p=>p.seen<=end),rr=seen.filter(p=>p.rr>0);
  const classes={N:0,S:0,V:0};
  for(const [at,label] of clip.labels)if(at<=end)classes[label]++;
  const valid=clip.frames[ticks-1][3];
  return {rate:rr.length?Math.round(600000*rr.length/rr.reduce((a,p)=>a+p.rr,0))/10:null,
    intervals:rr.length,...intervalChanges(seen),
    seconds:ticks/10,usable:valid/360,quality:100*valid/end,count:seen.length,classes};
}

export function dateOf(time=new Date()){
  return new Date(time-time.getTimezoneOffset()*60000).toISOString().slice(0,10);
}
function validDay(day){
  if(!/^\d{4}-\d\d-\d\d$/.test(day)||day.startsWith('0000'))return false;
  const value=new Date(day+'T00:00:00Z');
  return Number.isFinite(value.getTime())&&value.toISOString().slice(0,10)===day;
}
function due(p,day){
  const weekday=new Date(day+'T12:00:00').getDay()||7;
  const schedule=p.history.filter(h=>h.since<=day).pop();
  return !!(schedule?.mask & (1<<(weekday-1)));
}
export function streak(plan,today){
  if(!plan.checks.length||!plan.history.length)return 0;
  const completed=new Set(plan.checks);
  const first=plan.history[0].since;
  const cursor=new Date(today+'T12:00:00');
  let count=0;
  for(let day=today;day>=first;day=dateOf(cursor)){
    if(due(plan,day)){
      if(completed.has(day))count++;
      else if(day!==today)break;
    }
    cursor.setDate(cursor.getDate()-1);
  }
  return count;
}
// Python rounds exact ties to even. A week of four sleep entries can have
// a mean ending in .25 or .75, so toFixed alone would change the result.
function reportNumber(value,places){
  const scale=10**places,lower=Math.floor(value*scale);
  if(lower%2===0&&value*scale-lower===0.5&&Number.isInteger(value*2**(places+1)))return lower/scale;
  return Number(value.toFixed(places));
}
export function weekly(state,start,today){
  const cursor=new Date(start+'T12:00:00'),days=[];
  const moods={};
  let dueTotal=0,completed=0,journals=0;
  for(let i=0;i<7;i++){
    const date=dateOf(cursor);
    if(date<=today){
      const entry=state.journals[date];
      if(entry)journals++;
      if(entry?.mood)moods[entry.mood]=(moods[entry.mood]??0)+1;
      const tasks=state.plans.filter(p=>due(p,date));
      const done=tasks.filter(p=>p.checks.includes(date)).length;
      dueTotal+=tasks.length;completed+=done;
      days.push({date,has_journal:!!entry,sleep_minutes:entry?.sleep_minutes??null,activity_minutes:entry?.activity_minutes??null,
        mood:entry?.mood??null,plans_due:tasks.length,plans_completed:done});
    }
    if(i<6)cursor.setDate(cursor.getDate()+1);
  }
  const sum=values=>values.reduce((a,b)=>a+b,0);
  const sleep=days.map(d=>d.sleep_minutes).filter(Number.isFinite);
  const activity=days.map(d=>d.activity_minutes).filter(Number.isFinite);
  const end=dateOf(cursor);
  return {week_start:start,week_end:end,status:end<today?'completed_week':'partial_week',
    observed_days:days.length,journal_days:journals,daily_series:days,
    journal_coverage_rate:days.length?reportNumber(journals/days.length,4):null,mood_distribution:moods,
    sleep:{valid_days:sleep.length,mean_minutes:sleep.length?reportNumber(sum(sleep)/sleep.length,1):null},
    activity:{valid_days:activity.length,total_minutes:activity.length?sum(activity):null},
    plans:{due:dueTotal,completed,completion_rate:dueTotal?reportNumber(completed/dueTotal,4):null}};
}

// Validate before changing the encrypted archive, including edits to an
// existing day. Mirror the journal fields accepted by HeartLife on upload.
function journalError(day,today,entry){
  if(!validDay(day))return '请选择有效的记录日期';
  if(day>today)return '不能记录未来日期的日记';
  const {sleep_minutes:sleep,activity_minutes:activity,mood,symptom_tags:tags=[],note}=entry;
  for(const minutes of [sleep,activity]){
    if(minutes!=null&&(!Number.isInteger(minutes)||minutes<0||minutes>1440))return '时长需为 0 到 1440 之间的整数';
  }
  if(mood!=null&&!['very_good','good','neutral','bad','very_bad'].includes(mood))return '请选择有效的心情';
  if(!Array.isArray(tags)||tags.length>10)return '感受标签最多填写 10 个';
  if(tags.some(tag=>typeof tag!=='string'||!tag.trim()||Array.from(tag.trim()).length>30))return '请核对感受标签';
  if(note!=null&&(typeof note!=='string'||Array.from(note).length>1000))return '备注长度不能超过 1000 个字符';
  if(sleep==null&&activity==null&&!mood&&!tags.length&&!note?.trim())return '请至少记录一项有效内容';
}

export function lifeRequest(vault,name,origin=location.origin){
  const reply=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}});
  return async function request(path,init={}){
    const url=new URL(path,origin);
    if(url.origin!==origin||!url.pathname.startsWith('/api/v1/'))throw Error('仅可访问本机档案');
    const key=url.pathname.slice('/api/v1/'.length),params=url.searchParams,method=init.method||'GET';
    const body=JSON.parse(init.body||'{}'),today=dateOf(),state=vault.state;
    const [,section,id,action,day]=key.split('/');
    const write=async fn=>{
      try{return reply(await vault.change(fn)||{})}
      catch(e){
        if(e instanceof Response)return e;
        return reply({error:{message:'本机保存失败，请检查剩余空间'}},507);
      }
    };
    if(key==='auth/workbench'||key==='public-config')return reply({});
    if(key==='me')return reply({id:'local',account:name,nickname:name,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,roles:[]});
    if(key==='me/notifications'||key==='plan-templates')return reply({items:[]});
    if(key==='me/weekly-report'){
      const monday=new Date(today+'T12:00:00');
      monday.setDate(monday.getDate()+1-(monday.getDay()||7));
      const start=params.get('week_start')??dateOf(monday);
      if(!validDay(start)||new Date(start+'T12:00:00').getDay()!==1)
        return reply({error:{message:'周报起始日期必须是周一'}},422);
      if(start>today)return reply({error:{message:'不能查询未来周报'}},422);
      return reply(weekly(state,start,today));
    }
    if(key==='me/today')return reply({date:today,items:state.plans.filter(p=>due(p,today))
      .map(p=>({...p,streak:streak(p,today),plan_id:p.id,completed:p.checks.includes(today),today_completed:p.checks.includes(today)}))});
    if(section==='journals'){
      if(!id)return reply({items:Object.values(state.journals).filter(e=>e.local_date>=params.get('from')&&e.local_date<=params.get('to'))});
      if(!/^\d{4}-\d\d-\d\d$/.test(id))return reply({},400);
      if(method==='PUT'){
        const message=journalError(id,today,body);
        if(message)return reply({error:{message}},422);
        return write(s=>s.journals[id]={...body,local_date:id,recorded:true});
      }
      if(method==='DELETE')return write(s=>{delete s.journals[id]});
      return reply(state.journals[id]||{recorded:false});
    }
    if(section==='plans'){
      if(method==='GET')return reply({items:state.plans.map(p=>({...p,streak:streak(p,today)}))});
      const creating=!id&&method==='POST';
      return write(s=>{
        let p=s.plans.find(p=>p.id===id);
        if(creating){
          p={id:crypto.randomUUID(),active:true,history:[],checks:[]};
          s.plans.push(p);
        }
        if(!p)throw reply({error:{message:'找不到计划，请刷新后重试'}},404);
        if(action==='checkins'){
          if(!validDay(day)||day>today||!due(p,day))throw reply({error:{message:'只能在已到的计划日打卡'}},422);
          p.checks=p.checks.filter(d=>d!==day);
          if(method==='PUT')p.checks.push(day);
        }else{
          for(const field of ['title','template_key','reminder_time','reminder_enabled','active','weekday_mask'])
            if(field in body)p[field]=body[field];
          if(body.weekdays)p.weekday_mask=body.weekdays.reduce((m,d)=>m|(1<<(d-1)),0);
          p.weekday_mask??=127;
          p.weekdays=[1,2,3,4,5,6,7].filter(d=>p.weekday_mask&(1<<(d-1)));
          // Match the service's next-day scheduling. Keep today's denominator
          // and completed check-ins even when the last active plan is paused.
          if(creating||['active','weekday_mask','weekdays','reminder_time'].some(field=>field in body)){
            const effective=new Date(today+'T12:00:00');
            if(!creating)effective.setDate(effective.getDate()+1);
            const since=dateOf(effective);
            p.history=p.history.filter(h=>h.since!==since);
            p.history.push({since,mask:p.active?p.weekday_mask:0});
          }
        }
        return p;
      });
    }
    return reply({},404);
  };
}
