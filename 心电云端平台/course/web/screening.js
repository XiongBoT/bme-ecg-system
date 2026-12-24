// Shared by the desktop, linked WebView and offline replay. These gates describe
// the available evidence. They are not clinical thresholds for arrhythmia.
function sufficient({rate,usable,quality,intervals}){
  return rate>0&&usable>=10&&quality>=80&&intervals>=5;
}

// Only positions matched to a detector peak can be shown on the local trace.
export function reviewMarks(values,peaks,length){
  if(!sufficient(values)||values.source==='模拟测量')return [];
  return peaks.flatMap(({r,model},index)=>Number.isInteger(r)&&r>=0&&r<length&&
    ['S','V'].includes(model?.label)&&values.classes[model.label]>0?[index]:[]);
}

export function adjacentIntervals(peaks,index){
  if(index<1||index+1>=peaks.length)return null;
  const group=peaks.slice(index-1,index+2);
  if(group.some(p=>p.segment==null||p.segment!==group[1].segment||!Number.isFinite(p.rr)||p.rr<=0))return null;
  return group.map(p=>Math.round(p.rr));
}

export function adviceParts(text){
  const [context,...sections]=text.split('\n\n');
  const steps=[];
  let urgent='';
  for(const part of sections){
    const i=part.indexOf('　'),title=i<0?'':part.slice(0,i),body=part.slice(i+1);
    if(title==='就医提醒')urgent=body;
    else steps.push({title,body});
  }
  const factors=steps.findIndex(step=>step.title==='可能的诱因');
  if(factors!==-1)steps.push(...steps.splice(factors,1));
  return {context,steps,urgent};
}

export function screening({source,rate,usable,quality,intervals,pairs,changes,classes}){
  const sim=source==='模拟测量',personal=source==='本人实采';
  const title=source+(personal?' · 心电初筛':' · 教学初筛');
  if(!sufficient({rate,usable,quality,intervals})){
    return {title,summary:'有效信息不足，暂时无法给出初筛意见。',
      basis:'至少需要 10 秒有效信号、80% 质量通过率及 5 个有效心搏间期。',
      action:personal?'若无不适，可检查电极接触后静坐重测。':'可选更长、更稳定的片段。'};
  }
  const rateText=rate<60?'偏低':rate>100?'偏高':'在范围内';
  const reference='与成人静息参考值相比，平均心率'+rateText+'。';
  const rhythm=pairs<5?'节律评估依据不足。':changes>0?'相邻心搏间隔有波动。':'相邻心搏间隔较平稳。';
  const basis=[reference,rhythm,'多数成人静息参考为每分钟 60–100 次，活动、年龄和用药都会影响心率。'];
  if(pairs>=5)basis.push('可比较的 '+pairs+' 对相邻间隔中，'+changes+' 对相差超过 50 毫秒。波动本身不能确定心律失常。');
  let result,action;
  if(sim){
    result='模拟信号只用于体验测量流程，无法判断个人健康状况。';
    action='可展开查看波形，也可以换一种信号再试一次。';
  }else{
    const {N,S,V}=classes,total=N+S+V;
    const marks=[];
    if(V)marks.push('疑似室性异位心搏 '+V+' 搏');
    if(S)marks.push('疑似室上性异位心搏 '+S+' 搏');
    if(total)basis.push('模型完成 '+total+' 搏分类。室上性标记尤其容易误判，需核对原始波形。');
    if(marks.length)basis.unshift(marks.join('，')+'。');
    result=marks.length?'可能有早搏，心脏比预期提前跳动，有时会让人觉得漏跳了一拍。':
      total?'本段未提示明显的提前心跳，短时记录仍不能排除间歇性异常。':'未完成逐搏分类，无法判断是否有提前心跳。';
    action='如反复心慌，请记下发作时间、持续多久和当时的活动，带记录就医。';
    if(!personal)action='仅供学习，不代表你的健康状况。'+action;
  }
  return {title,summary:result,action,basis:basis.join('')};
}

export function renderScreening(container,values){
  const {title,summary,basis,action}=screening(values);
  const item=(tag,text)=>{
    const node=document.createElement(tag);
    node.textContent=text;
    return node;
  };
  const details=item('details','');
  details.append(item('summary','判断依据与局限'),item('p',basis));
  const next=item('div','');
  next.append(item('b','下一步'),document.createTextNode(action));
  container.replaceChildren(item('strong',title),item('div',summary),next,details);
}

// Use only the open report. Neighbouring RR values meet at the middle peak.
// Positions and individual RR values never enter the consent payload.
export function reviewPoints(peaks){
  const choices=[];
  for(let i=1;i+1<peaks.length;i++){
    const a=peaks[i-1],b=peaks[i],c=peaks[i+1];
    if(a.segment!==b.segment||b.segment!==c.segment||!(a.r<b.r&&b.r<c.r)||
       !Number.isFinite(b.rr)||!Number.isFinite(c.rr))continue;
    choices.push({r:b.r,type:b.model?.label,diff:Math.abs(b.rr-c.rr),
      intervals:Math.round(b.rr)+' → '+Math.round(c.rr)+' 毫秒'});
  }
  choices.sort((a,b)=>b.diff-a.diff);
  const selected=[];
  function add(beat,kind){
    if(beat)selected.push({r:beat.r,kind,intervals:beat.intervals});
  }
  add(choices.find(p=>p.type==='S'),'疑似室上性');
  add(choices.find(p=>p.type==='V'),'疑似室性');
  if(!selected.length)add(choices[0],'间隔差最大处');
  if(selected.length===1){
    const rest=choices.filter(p=>p.r!==selected[0].r);
    const unmarked=rest.find(p=>p.type==='N');
    if(unmarked&&choices.some(p=>p.type==='S'||p.type==='V'))add(unmarked,'未标记处');
    else add(rest.at(-1),'对照位置');
  }
  return selected;
}

// The confirmation must describe every outgoing field, even with a newer server.
export function consentText({provider,model,metrics:m,scope}){
  if(scope!=='patient-v3'||!m||!['实采','公开回放'].includes(m.source))return null;
  const fields=['seconds','usable_seconds','quality_percent','mean_bpm','rr_pairs','rr_over_50ms',
                'classified','s_beats','v_beats'];
  if(Object.keys(m).length!==fields.length+1||fields.some(key=>!Number.isFinite(m[key])))return null;
  return [
    '仅本次发送至 '+provider+'（'+model+'）',
    m.source+' · 总时长 '+m.seconds+' 秒 · 有效 '+m.usable_seconds+' 秒',
    '质量 '+m.quality_percent+'% · 平均心率 '+m.mean_bpm+' 次/分',
    '相邻间隔 '+m.rr_pairs+' 对，差值超过 50 毫秒 '+m.rr_over_50ms+' 对',
    '已分类 '+m.classified+' 搏，疑似室上性 '+m.s_beats+' 搏、室性 '+m.v_beats+' 搏',
    '不发送账号、日记或波形。服务可能计费，继续吗？'
  ].filter(Boolean).join('\n');
}
