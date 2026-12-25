'use strict';
// The workspace supplies 360 Hz traces, with one quality state per 36 samples.
// Use the same five-second time base and ADC scale, without filling gaps or
// reading beyond an early stop. Index 900 is always the selected R peak.
export function stripTraces(strips,filtered,frames,length){
  const rows=[];
  let low=Infinity,high=-Infinity;
  for(const strip of strips){
    const samples=Array.from({length:1800},(_,i)=>{
      const n=strip.r+i-900;
      if(n<0||n>=length||frames[Math.floor(n/36)]?.[0]!=='good')return null;
      return Number.isFinite(filtered[n])?filtered[n]:null;
    });
    if(samples[900]==null)continue;
    for(const v of samples){
      if(v==null)continue;
      low=Math.min(low,v);high=Math.max(high,v);
    }
    const guides=(strip.neighbours||[]).map(n=>900+n-strip.r).filter(x=>samples[x]!=null);
    rows.push({...strip,samples,guides});
  }
  return rows.map(row=>({...row,bounds:[low,high]}));
}

// SVG keeps thin peaks sharp on resized screens and on the printed report.
function stripWave({samples,guides,bounds:[low,high]}){
  const node=tag=>document.createElementNS('http://www.w3.org/2000/svg',tag);
  const svg=node('svg'),trace=node('path');
  svg.setAttribute('viewBox','0 0 1800 100');
  svg.setAttribute('preserveAspectRatio','none');
  svg.setAttribute('aria-hidden','true');
  const y=v=>high===low?50:92-84*(v-low)/(high-low);
  let d='',start=true;
  samples.forEach((v,i)=>{
    if(v==null){start=true;return}
    d+=(start?'M':'L')+i+' '+y(v).toFixed(2);
    start=false;
  });
  trace.setAttribute('d',d);
  trace.setAttribute('vector-effect','non-scaling-stroke');
  for(const x of guides){
    const line=node('path');
    line.setAttribute('d','M'+x+' 0V100');
    line.setAttribute('class','rr-guide');
    line.setAttribute('vector-effect','non-scaling-stroke');
    svg.append(line);
  }
  svg.append(trace);
  return svg;
}

export function renderStrips($,evidence,filtered,frames,length,inspect){
  const list=$('strip-list');
  list.replaceChildren();
  if(!evidence)return;
  const traces=stripTraces(evidence.strips,filtered,frames,length);
  $('strip-detail').textContent=evidence.detail;
  $('strip-heading').textContent=traces.length>1?'心搏片段对照':'心搏片段';
  const span=(style,text)=>{
    const el=document.createElement('span');
    el.className=style;el.textContent=text;
    return el;
  };
  for(const t of traces){
    const button=document.createElement('button');
    button.className='strip-hit';button.type='button';
    button.dataset.sample=t.r;
    const pos=(t.r/360).toFixed(2)+' 秒';
    const title=span('strip-title',t.kind);
    title.append(span('strip-time',pos));
    const wave=span('strip-wave','');
    wave.append(stripWave(t));
    const order=t.before===t.after?'两侧相同（取整）':t.before<t.after?'先短后长':'先长后短';
    const interval=span('strip-interval','前 '+t.before+' → 后 '+t.after+' 毫秒');
    const action=span('strip-action',order);
    action.append(span('strip-open','查看原波形 ›'));
    button.append(title,wave,interval,action);
    button.onclick=()=>inspect(t.r);
    list.append(button);
  }
}

export function bindPlots($){
const blue='#466bb6', teal='#008776', red='#ce573f';
const fix=(n,p=1)=>Number.isFinite(n)?n.toFixed(p):'—';
const clock=t=>String(Math.floor(t/60)).padStart(2,'0')+':'+String(Math.floor(t%60)).padStart(2,'0');
const clamp=(x,a,b)=>Math.max(a,Math.min(x,b));
const stateText={good:'信号可用',settling:'滤波稳定中',collecting:'正在评估',recovering:'恢复中',flat:'信号平直',noisy:'噪声过强',invalid:'数据无效',saturated:'饱和',no_peaks:'等待心搏',interrupted:'数据中断'};
function surface(id){
  const el=$(id),d=window.devicePixelRatio||1,w=el.clientWidth,h=el.clientHeight;
  if(el.width!==Math.round(w*d)||el.height!==Math.round(h*d)){
    el.width=Math.round(w*d);el.height=Math.round(h*d);
  }
  const c=el.getContext('2d');c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,w,h);
  c.font='11px Segoe UI, Microsoft YaHei';c.fillStyle='#667d89';c.textBaseline='middle';
  return {c,w,h};
}
function path(c,points,color,width=1.6){
  let open=false;c.strokeStyle=color;c.lineWidth=width;c.lineJoin='round';c.beginPath();
  for(const point of points){
    if(!point){open=false;continue}
    if(open)c.lineTo(...point);else c.moveTo(...point);
    open=true;
  }
  c.stroke();
}
function dot(c,x,y,color,r=3){
  c.fillStyle=color;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill();
}
function chart(id,series,end,label,markers=false,focus=null){
  const {c,w,h}=surface(id),left=id==="energy"?58:39,right=w-13,base=h-22;
  const values=series.flatMap(s=>s[1].filter(Boolean).map(p=>p[1]));
  if(!values.length){c.fillText('有效数据不足',20,h/2);return}
  const lo=Math.floor(Math.min(...values))-2,hi=Math.ceil(Math.max(...values))+2;
  const x=t=>left+(right-left)*t/Math.max(1,end),y=v=>base-(base-12)*(v-lo)/(hi-lo);
  for(let i=0;i<=4;i++){
    const v=lo+i*(hi-lo)/4,px=x(i*end/4);
    path(c,[[left,y(v)],[right,y(v)]],'#e4ecef',1);
    c.fillText(fix(v,0),3,y(v));const text=label(i*end/4);c.fillText(text,Math.min(px-10,w-c.measureText(text).width-2),h-8);
  }
  if(focus!==null)path(c,[[x(focus),8],[x(focus),base]],'#e59e4a',1.5);
  for(const [color,points] of series){
    const mapped=points.map(p=>p?[x(p[0]),y(p[1])]:null);
    path(c,mapped,color);
    if(markers)for(const p of mapped)if(p)dot(c,...p,color,3);
  }
}
function drawWave(id,values,start,end,peaks,color,focus=-1,cutoff=end){
  const {c,w,h}=surface(id),l=41,r=w-12,b=h-20,step=(r-l)/(end-start);
  const data=values.slice(start,Math.min(end,cutoff));
  if(!data.length)return;
  const lo=Math.min(...data),hi=Math.max(...data);
  const x=i=>l+(i-start)*step,y=v=>b-8-(b-19)*(v-lo)/Math.max(1,hi-lo);
  c.fillStyle='#f7fbfb';c.fillRect(l,0,r-l,b);
  for(let i=0;i<=10;i++){
    const px=l+(r-l)*i/10;
    path(c,[[px,0],[px,b]],'#dce9ea',.8);
    if(i%(w<500?5:2)===0){c.fillStyle='#66818b';const txt=fix((start+(end-start)*i/10)/360,1)+'s';c.fillText(txt,Math.min(px-15,w-c.measureText(txt).width-2),h-8)}
  }
  for(let i=0;i<=4;i++){
    const v=lo+i*(hi-lo)/4;
    path(c,[[l,y(v)],[r,y(v)]],'#e2eced',.8);
    if(i%2===0&& (hi!==lo||i===0)) c.fillText(fix(v,0),2,y(v));
  }
  path(c,data.map((v,i)=>[x(i+start),y(v)]),color,1.45);
  for(const p of peaks){
    if(p.r<start||p.r>=end||p.r>=cutoff||p.r>=values.length) continue;
    if(p.r===focus)path(c,[[x(p.r),0],[x(p.r),b]],'#d7782b',1.5);
    dot(c,x(p.r),y(values[p.r]),p.r===focus?'#db711c':color,p.r===focus?5:3);
  }
}
function drawTrack(id,frames,limit){
  const {c,w,h}=surface(id);c.fillStyle='#e9eff2';c.fillRect(0,0,w,h);
  for(let i=0;i<limit;i++){
    const s=frames[i][0];
    c.fillStyle=s==='good'?'#22a58d':['settling','collecting','recovering'].includes(s)?'#ecb858':'#db6a55';
    c.fillRect(i*w/frames.length,0,w/frames.length+1,h);
  }
}
function spark(frames,k){
  const {c,w,h}=surface('spark'),list=frames.slice(Math.max(0,k-300),k);
  const points=list.map((f,i)=>f[1]==null?null:[w*(i+300-list.length)/300,clamp(h/2-(f[1]-76)*1.4,3,h-3)]);
  path(c,points,'#6be1c3',2);
}
function pointer(e,left=0,right=0){
  return clamp((e.offsetX-left)/(e.currentTarget.clientWidth-left-right),0,1);
}
return {blue,teal,red,fix,clock,clamp,stateText,surface,chart,drawWave,drawTrack,spark,pointer};
}
