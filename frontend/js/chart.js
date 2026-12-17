import {$,colors,fmt,all,warn} from './ui.js'
const plot=$('plot')
export function clear(){
 meta=null;traces=[];cursor=null;axes=null;zoom.clear();hidden.clear()
 Plotly.purge(plot)
 plot.cursorBound=false
 for(const id of ['legend','stats','metrics','stamp','origin','info','plot'])$(id).replaceChildren()
 $('source').textContent='Awaiting capture'
 $('deltas').hidden=true
 $('cursors').classList.remove('active')
}
export let meta, traces=[]
let grid=true,dragmode='zoom'
// Keep only deliberate interactions. Plotly's inferred ranges may belong to
// an earlier frame with an entirely different timebase or channel scale.
const zoom=new Map()
const hidden=new Set()
let cursor=null, split=false, axes=null, width=1.9
const spectrum=()=>meta?.analysis==='Spectrum'
function timeRange(){
 const x=traces[0].x
 if(x.length>1)return [x[0],x.at(-1)]
 const half=(meta.dt||1)/2
 return [x[0]-half,x[0]+half]
}
function voltageRange(series){
 let lo=Infinity,hi=-Infinity
 for(const {y} of series){
  for(const sample of y){
   lo=Math.min(lo,sample)
   hi=Math.max(hi,sample)
  }
 }
 const pad=(hi-lo)*.08||Math.max(Math.abs(lo)*.05,.001)
 return [lo-pad,hi+pad]
}
function axisRange(key,fit){
 const manual=axes&&(key==='xaxis'?axes.slice(0,2):axes.slice(2))
 return {autorange:false,range:[...(zoom.get(key)||manual||fit)]}
}
function rememberView(event){
 for(const key of Object.keys(event)){
  const axis=key.split('.')[0]
  if(!/^[xy]axis\d*$/.test(axis))continue
  if(event[axis+'.autorange'])zoom.delete(axis)
  else if(key.startsWith(axis+'.range'))zoom.set(axis,[...plot._fullLayout[axis].range])
 }
 $('reset').classList.toggle('active',!!axes||zoom.size>0)
}
function deltas(){
 $('deltas').hidden=!cursor
 if(!cursor)return
 const dx=Math.abs(cursor[1]-cursor[0]),dy=Math.abs(cursor[3]-cursor[2])
 $('deltas').textContent=(spectrum()?'Δf ':'Δt ')+fmt(dx,spectrum()?'Hz':'s')+'   ·   ΔV '+fmt(dy,'V')+(spectrum()?'':'   ·   1/Δt '+fmt(1/dx,'Hz'))
}
function lines(){
 const shapes=[]
 if(cursor){
  for(const [i,v] of cursor.entries()){
   const coords=i<2?{x0:v,x1:v,y0:0,y1:1,yref:'paper'}:{y0:v,y1:v,x0:0,x1:1,xref:'paper'}
   shapes.push({...coords,type:'line',editable:true,line:{color:i%2?'#fff':'#9dbafa',dash:'dash',width:1.6}})
  }
 }
 if(meta.pid&&!split){
  const {target,band,start}=meta.pid
  for(const y of [target+band,target-band])shapes.push({type:'line',x0:start,x1:meta.first+meta.duration,y0:y,y1:y,line:{color:'#78d6a5',width:1,dash:'dot'}})
 }
 return shapes
}
export function render(buffer){
 const view=new DataView(buffer)
 const size=view.getUint32(0,true)
 let offset=4+size
 const previous=spectrum()
 const last=meta
 meta=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,4,size)))
 const newSource=last?.source!==meta.source
 const changedWindow=['mode','start','received','dt','first','duration'].some(k=>last?.[k]!==meta[k])
 const changedChannels=String(last?.channels)!==String(meta.channels)
 if(newSource||changedChannels)hidden.clear()
 if(newSource||previous!==spectrum())axes=null
 if(newSource||previous!==spectrum()||changedWindow||changedChannels){
  zoom.clear();cursor=null;$('cursors').classList.remove('active')
 }
 traces=Object.entries(meta.sizes).map(([key,n])=>{
  const x=[],y=[]
  for(let i=0;i<n;i++,offset+=16){
   x.push(view.getFloat64(offset,true))
   y.push(view.getFloat64(offset+8,true))
  }
  return {x,y,name:'CH'+key,channel:+key}
 })
 $('stamp').textContent=new Date(meta.timestamp).toLocaleTimeString()
 $('source').textContent=meta.analysis==='Waveform'&&meta.source==='CSV'?'Imported CSV':meta.source+'  /  '+(meta.analysis==='Waveform'?meta.mode:meta.analysis)
 $('stats').innerHTML=[['Sample rate',fmt(meta.rate,'Sa/s')],['Interval',fmt(meta.dt,'s')],['Received / ch',meta.received.toLocaleString()],['Duration',fmt(meta.duration,'s')]].map(([k,v])=>`<div><small>${k}</small>${v}</div>`).join('')
 draw()
 plot.dispatchEvent(new Event('capture'))
}
export function draw(){
 if(!meta)return
 // Plotly includes data-coordinate annotations in autorange. A remote trigger
 // can otherwise squeeze a short RAW window into a fraction of a pixel.
 const showTrigger=!spectrum()&&meta.first<=0&&meta.first+meta.duration>=0
 const time=timeRange()
 const visible=traces.filter(t=>!hidden.has(t.channel))
 const voltage=voltageRange(visible.length?visible:traces)
 const precision=Math.min(12,4+Math.max(0,Math.ceil(Math.log10(Math.abs(meta.first)/(meta.duration||1)))))
 const style={gridcolor:'#24344c',zerolinecolor:'#4b6080',showgrid:grid,zeroline:grid,exponentformat:'SI',ticks:'outside',ticklen:6,tickcolor:'transparent',nticks:10}
 const layout={paper_bgcolor:'#0d1627',plot_bgcolor:'#0d1627',margin:{l:65,r:26,t:10,b:50},
  font:{color:'#95a9c5',family:'Menlo,Consolas,monospace',size:11},showlegend:false,
  xaxis:{...style,...axisRange('xaxis',time),tickformat:spectrum()?'.4~s':'.'+precision+'~s',nticks:precision>6?5:10,
   title:{text:spectrum()?'Frequency (Hz)':'Time (s)',font:{size:11},standoff:9}},
  yaxis:{...style,...axisRange('yaxis',voltage),title:{text:'Voltage (V)',font:{size:11},standoff:10}},
  shapes:lines(),dragmode,hovermode:'closest',
  annotations:showTrigger?[{x:0,y:1.035,yref:'paper',text:'▼',showarrow:false,font:{size:15,color:'#f9a945'}}]:[]}
 if(split&&traces.length>1)layout.xaxis.anchor='y'+traces.length
 if(!axes){
  layout.xaxis.minallowed=time[0]
  layout.xaxis.maxallowed=time[1]
 }
 const data=traces.map(({x,y,name,channel},i)=>{
  let suffix=''
  if(split){
   suffix=i?String(i+1):''
   const count=traces.length
   layout['yaxis'+suffix]={...style,domain:[1-(i+1)/count+.015,1-i/count-.015],nticks:4,
    title:{text:name+' (V)',font:{size:10,color:colors[channel]}},
    ...axisRange('yaxis'+suffix,voltageRange([traces[i]]))}
  }
  return {x,y,name,yaxis:'y'+suffix,mode:x.length===1?'markers':'lines',visible:!hidden.has(channel),
   line:{color:colors[channel],width},hovertemplate:'%{x:.10~s}'+(spectrum()?'Hz':'s')+' · %{y:.5~s}V'}
 })
 deltas()
 $('reset').classList.toggle('active',!!axes||zoom.size>0)
 Plotly.react(plot,data,layout,{displayModeBar:false,scrollZoom:true,displaylogo:false,doubleClick:false})
 if(!plot.cursorBound){
  plot.cursorBound=true
  plot.on('plotly_doubleclick',reset)
  plot.on('plotly_relayout',e=>{
   rememberView(e)
   if(!cursor)return
   for(let i=0;i<4;i++){
    const v=e['shapes['+i+'].'+(i<2?'x0':'y0')]
    if(Number.isFinite(v))cursor[i]=v
   }
   deltas()
  })
 }
 $('legend').innerHTML=''
 for(const t of traces){
  const b=document.createElement('button')
  b.style.setProperty('--c',colors[t.channel])
  b.innerHTML='<span></span>'+t.name
  b.classList.toggle('off',hidden.has(t.channel))
  b.onclick=()=>{if(!hidden.delete(t.channel))hidden.add(t.channel);draw()}
  $('legend').append(b)
 }
}
export function reset(){zoom.clear();axes=null;draw()}
$('reset').onclick=reset
$('grid').onclick=()=>{$('grid').classList.toggle('active',grid=!grid);draw()}
for(const m of ['pan','zoom'])$(m).onclick=()=>{
 dragmode=m
 for(const k of ['pan','zoom'])$(k).classList.toggle('active',m===k)
 draw()
}
$('expand').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('scope').requestFullscreen()
new ResizeObserver(()=>{if(plot.data&&plot.clientWidth)Plotly.Plots.resize(plot)}).observe(plot)
function bounds(){
 const layout=plot._fullLayout
 return [...layout.xaxis.range,...layout.yaxis.range]
}
$('cursors').onclick=()=>{
 if(!meta)return warn('Acquire a waveform first')
 if(cursor)cursor=null
 else{
  const [a,b,c,d]=bounds()
  cursor=[a+(b-a)*.3,a+(b-a)*.7,c+(d-c)*.3,c+(d-c)*.7]
 }
 $('cursors').classList.toggle('active',!!cursor)
 draw()
}
$('view').onclick=()=>{
 if(!meta)return warn('Acquire a waveform first')
 const xy=bounds()
 $('split').checked=split
 $('width').value=width
 $('auto').checked=!axes
 $('bounds').hidden=!axes
 $('bounds').innerHTML=['X min','X max','Y min','Y max'].map((name,i)=>
  `<label>${name} (${i>=2?'V':spectrum()?'Hz':'s'})<input type="number" step="any" value="${xy[i]}"></label>`).join('')
 $('palette').innerHTML=all.map(ch=>`<label>CH${ch}<input type="color" value="${colors[ch]}"></label>`).join('')
 $('display').showModal()
}
$('auto').onchange=()=>$('bounds').hidden=$('auto').checked
$('applyView').onclick=()=>{
 const xy=Array.from($('bounds').querySelectorAll('input'),el=>el.valueAsNumber)
 if(!$('auto').checked&&!(xy[0]<xy[1]&&xy[2]<xy[3]))return warn('Check axis limits')
 if(!(+ $('width').value>=.25&&+$('width').value<=10))return warn('Choose a line width from 0.25 to 10 px')
 axes=$('auto').checked?null:xy
 width=+$('width').value
 split=$('split').checked
 $('palette').querySelectorAll('input').forEach((el,i)=>colors[i+1]=el.value)
 $('channels').querySelectorAll('label').forEach((el,i)=>el.style.setProperty('--c',colors[i+1]))
 zoom.clear()
 draw()
 plot.dispatchEvent(new Event('capture'))
 $('display').close()
}
