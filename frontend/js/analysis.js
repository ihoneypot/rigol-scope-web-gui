import {$,api,fmt,colors} from './ui.js'
import {meta,traces,render} from './chart.js'

const expanded=new Set()
const unit=k=>{
 if(['Frequency','Dominant','Oscillation'].includes(k))return 'Hz'
 if(['Period','Rise','Fall','Delay','Peak','Settling'].includes(k))return 's'
 if(['Duty','Overshoot','Undershoot'].includes(k))return '%'
 return k==='Phase'?'°':'V'
}
const labels={Max:'Maximum',Min:'Minimum',Vpp:'Peak-to-peak',DC:'DC offset',Noise:'Noise est.',Std:'Std. dev.',Delay:'Delay',Error:'Steady-state error',Peak:'Peak time'}
function rows(obj,keys){
 return keys.map(k=>`<div><span>${labels[k]||k}</span><b>${fmt(obj[k],unit(k))}</b></div>`).join('')
}
function spark(y){
 const lo=Math.min(...y),span=Math.max(...y)-lo||1
 const points=[]
 for(let i=0;i<y.length;i+=Math.max(1,Math.floor(y.length/170)))points.push([i*60/y.length,18-(y[i]-lo)*15/span])
 return `<svg width="61" height="21" aria-hidden="true"><polyline points="${points.join(' ')}" fill="none" stroke="var(--c)" stroke-width="1.5"/></svg>`
}
export function measures(){
 $('origin').textContent=meta.origin+(meta.options?.filter&&meta.options.filter!=='Off'?' · filtered':'')
 let html=''
 if(meta.pid){
  html+='<section class="values"><b>PID · ±'+meta.options.tolerance+'%</b>'+rows(meta.pid.values,Object.keys(meta.pid.values))+'</section>'
 }
 for(const {channel:ch,y,name} of traces){
  const values=meta.measures[ch]
  const keys=['Vpp','RMS','Frequency']
  for(const key of ['Dominant','Phase','Delay'])if(key in values)keys.push(key)
  const roles=Object.entries(meta.pid?.roles||{}).filter(([,n])=>n===ch).map(([k])=>k).join(', ')
  html+=`<section class="values" style="--c:${colors[ch]}">
   <button data-channel="${ch}" aria-expanded="${expanded.has(ch)}"><i></i>${name}${roles?' · '+roles:''}<span class="spacer"></span>${spark(y)}</button>
   ${rows(values,keys)}${expanded.has(ch)?rows(values,Object.keys(values).filter(k=>!keys.includes(k))):''}</section>`
 }
 $('metrics').innerHTML=html
 for(const el of $('metrics').querySelectorAll('button'))el.onclick=()=>{
  const ch=+el.dataset.channel
  if(!expanded.delete(ch))expanded.add(ch)
  measures()
 }
}
const roles=['reference','feedback','error','output','motor']
function analysisForm(){
 const kind=$('analysisKind').value
 const pid=kind==='PID'
 $('python').hidden=kind==='Scope'
 $('band').hidden=!pid
 $('roles').innerHTML=roles.slice(0,pid?5:1).map((key,i)=>{
  const choices=meta.channels.map(ch=>`<option value="${ch}" ${i<2&&meta.channels[i]===ch?'selected':''}>CH${ch}</option>`).join('')
  return `<label>${['Reference / setpoint','Feedback','Error','Controller output','Motor control'][i]}<select id="r-${key}">${i>=2?'<option value="">Unassigned</option>':''}${choices}</select></label>`
 }).join('')
 $('explain').textContent={
 Waveform:'Phase and delay compare periodic signals of matching frequency. Export preserves the original samples.',
 Spectrum:'Hann window · DC removed · peak volts. Measurements use the time signal.',
 PID:'Use a single step and feedback with matching units. Optional channels label the response traces. An assigned error signal supplies steady-state error.',
 Scope:'Read current scope measurements over SCPI. The screen may differ from the captured data.'
 }[kind]
}
$('analyze').onclick=()=>{
 if($('scpi').disabled&&$('analysisKind').value==='Scope')$('analysisKind').value='Waveform'
 analysisForm()
 $('analysis').showModal()
}
$('analysisKind').onchange=analysisForm
$('filter').onchange=()=>$('cutoffLabel').hidden=$('filter').value==='Off'
$('calculate').onclick=async()=>{
 const options={kind:$('analysisKind').value,filter:$('filter').value,cutoff:+$('cutoff').value,tolerance:+$('tolerance').value}
 for(const role of roles)if($('r-'+role))options[role]=+$('r-'+role).value||null
 $('calculate').disabled=true
 try{
  const result=await api('analysis/'+meta.id,options)
  render(await result.arrayBuffer())
  $('analysis').close()
  $('right').scrollTop=0
 }finally{$('calculate').disabled=false}
}
export function saveMeasures(){
 let text='Capture,Source,Channel,Measurement,Value,Unit\n'
 for(const [ch,values] of Object.entries({...meta.measures,...(meta.pid?{PID:meta.pid.values}:{})})){
  for(const [key,value] of Object.entries(values))text+=[meta.id,meta.origin,ch,key,value??'',unit(key)].join(',')+'\n'
 }
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([text],{type:'text/csv'}))
 a.download=($('filename').value||'measurements-'+Date.now())+'.csv'
 a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
