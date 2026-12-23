// The same three-way comparison is used by the offline phone and Windows.
// Only explicit trash flags propagate. Absence, even on a complete read,
// never authorizes a delete or resurrection of a previously known item.
(function(scope){
  'use strict';
  function stable(x){
    if(Array.isArray(x))return x.map(stable);
    if(!x||typeof x!=='object')return x;
    return Object.fromEntries(Object.keys(x).sort().map(k=>[k,stable(x[k])]));
  }
  const equal=(a,b)=>JSON.stringify(stable(a))===JSON.stringify(stable(b));
  const id=x=>x.replaceAll('-','').toLowerCase();
  const key=x=>x.type+':'+(x.type==='journal'?x.day:id(x.id));
  function merge(base,left,right){
    if(equal(left,right)||equal(right,base))return left;
    if(equal(left,base))return right;
    if(!base||!left||!right||left.trash||right.trash||left.type==='ecg')return null;
    const result={...right};
    const choose=(a,b,c)=>equal(a,b)?c:equal(a,c)||equal(b,c)?b:undefined;
    if(left.type==='journal'){
      result.entry={};
      for(const name of Object.keys(right.entry)){
        const value=choose(base.entry[name],left.entry[name],right.entry[name]);
        if(value===undefined)return null;
        result.entry[name]=value;
      }
    }else{
      const schedule=({active,weekdays,history,start_date,end_date})=>({active,weekdays,history,start_date,end_date});
      const reminder=({reminder_time,reminder_enabled})=>({reminder_time,reminder_enabled});
      for(const select of [schedule,reminder,x=>({title:x.title}),x=>({template_key:x.template_key})]){
        const group=choose(select(base),select(left),select(right));
        if(!group)return null;
        for(const [k,v] of Object.entries(group))if(v!==undefined)result[k]=v;
      }
      result.checks=Array.from(new Set([...left.checks,...right.checks])).sort().filter(d=>
        choose(base.checks.includes(d),left.checks.includes(d),right.checks.includes(d)));
    }
    return result;
  }
  function compare(local,cloud,memory,aliases={}){
    const pairs=new Map();
    for(const row of local){
      const item={...row.item};
      const leftId=item.id;
      if(item.type==='plan')item.id=aliases[id(item.id)]||id(item.id);
      if(pairs.has(key(item)))throw Error('本机存在重复编号');
      pairs.set(key(item),{left:{...row,item},leftId});
    }
    for(const row of cloud){
      const k=key(row.item),pair=pairs.get(k)||{};
      if(pair.right)throw Error('云端存在重复编号');
      pair.right=row;
      pairs.set(k,pair);
    }
    const changes=[];
    for(const [k,pair] of pairs){
      const a=pair.left?.item,b=pair.right?.item;
      const last=memory[k]||{};
      if((!a||!b)&&last.base)continue;
      const base=last.attempt&&equal(last.attempt,b)?last.source||last.attempt:last.base;
      if(equal(a,b)&&equal(a,last.base)&&!last.attempt&&!last.conflict&&pair.right?.revision===last.revision)continue;
      const value=!a?b:!b?a:merge(base,a,b);
      changes.push({...pair,key:k,value,conflict:!value});
    }
    return changes;
  }
  function failure(status){return Object.assign(Error('同步会话或响应无效'),{status})}
  async function snapshot(send,account,known){
    const rows=[],aliases={};
    for(const channel of ['life','ecg']){
      let after='';
      const seen=new Set();
      do{
        if(seen.has(after))throw failure(502);
        seen.add(after);
        const data=await send({channel,after,...(channel==='life'&&!after?{known}:{})});
        if(channel==='life'?data.profile!==account.profile:data.owner!==account.owner)throw failure(403);
        if(!Array.isArray(data.items)||data.items.some(r=>!r?.revision||!r.item||
           !(channel==='ecg'?r.item.type==='ecg':['journal','plan'].includes(r.item.type))))throw failure(502);
        if(data.aliases)Object.assign(aliases,data.aliases);
        rows.push(...data.items);
        after=data.next;
      }while(after);
    }
    return {rows,aliases};
  }
  const write=(item,base)=>({channel:item.type==='ecg'?'ecg':'life',item,base:base??null});
  // Windows and the cloud are both revision-guarded stores. The encrypted
  // checkpoint belongs to one specific pair of accounts and profiles.
  async function reconcile(pull,local,push,remote,memory,save,choices={}){
    const a=await snapshot(pull,local,[]);
    const plans=a.rows.filter(r=>r.item.type==='plan').map(r=>r.item.id);
    const b=await snapshot(push,remote,plans);
    const conflicts=[];
    let changed=0,blocked=0;
    async function submit(send,item,base){
      try{
        const result=await send(write(item,base));
        if(!result?.revision)throw failure(502);
        return result;
      }catch(e){
        if(e.status!==409&&e.status!==422)throw e;
        blocked++;
        return null;
      }
    }
    for(const row of compare(a.rows,b.rows,memory,b.aliases)){
      const {key:k,left,right,leftId}=row;
      let {value}=row;
      if(row.conflict){
        const decision=choices[k];
        if(decision?.local!==left.revision||decision?.cloud!==right.revision||
            !['local','cloud'].includes(decision.side)||left.item.type==='ecg'&&
            !equal({...left.item,trash:right.item.trash},right.item)){
          conflicts.push(row);
          continue;
        }
        value=decision.side==='local'?left.item:right.item;
      }
      let revision=right?.revision;
      if(!equal(value,right?.item)){
        memory[k]={...memory[k],attempt:value,source:left.item};
        await save();
        const result=await submit(push,value,revision);
        if(!result)continue;
        revision=result.revision;
        changed++;
      }
      if(!equal(value,left?.item)){
        const item=leftId&&value.type==='plan'?{...value,id:leftId}:value;
        const result=await submit(pull,item,left?.revision);
        if(!result)continue;
        changed++;
      }
      memory[k]={base:value,revision};
      await save();
    }
    return {changed,blocked,conflicts};
  }
  const api={merge,compare,snapshot,equal,key,id,write,failure,reconcile};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else scope.ECGReplica=api;
})(globalThis);
