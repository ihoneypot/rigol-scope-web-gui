import {measures,saveMeasures} from './analysis.js'
import {controls} from './controls.js'
import {$,api,warn,icon,fmt,icons,checks,checked,all} from './ui.js'
import {meta,render,reset,clear} from './chart.js'
window.addEventListener('unhandledrejection',e=>warn(e.reason.message))
icons()
checks('channels',all)
$('plot').addEventListener('capture',()=>{
 measures()
 $('analyze').disabled=!!state?.monitoring
 $('scpi').disabled=meta.source!=='DS1054Z'||$('physical').disabled
 statistics()
})
let state, paused=false, pending, lastError, started=0
function status(s){
 state=s
 if(!s.frame){pending=null;if(meta)clear()}
 if(s.connection){
  $('simulation').checked=s.connection.simulation
  $('ip').value=s.connection.ip
  $('port').value=s.connection.port
 }
 const active=!!s.identity, connected=!!s.connection
 const session=s.session
 const monitoring=s.monitoring, recording=monitoring&&session.recording
 const trigger=s.settings.trigger
 const hint=active&&!s.connection.simulation&&meta?.source!=='CSV'&&(
  trigger==='STOP'?'Scope stopped · Frozen memory. Select Live to start acquisition.':
  trigger==='WAIT'?'Waiting for a trigger. Check the trigger source and level, or select Auto sweep.':'')
 $('scopeStatus').textContent=hint||''
 $('scopeStatus').hidden=!hint
 if(s.error&&s.error!==lastError)warn(s.error)
 lastError=s.error
 controls(s)
 $('controls').inert=monitoring
 for(const id of ['mode','count','duration','unit','start','interval','channels','limit','limitType'])$(id).inert=monitoring
 $('channels').classList.toggle('locked',monitoring)
 $('live').innerHTML=monitoring||s.busy?icon('stop')+'Stop':icon('play')+'Live'
 $('live').disabled=!active||!!recording
 $('pause').hidden=!monitoring
 $('record').disabled=!active||(monitoring&&!recording)
 $('record').innerHTML=icon(recording?'stop':'record')+(recording?'Stop':'Record')
 $('connect').disabled=$('simulation').disabled=monitoring||s.busy
 $('import').disabled=$('export').disabled=monitoring||s.busy
 $('physical').disabled=!active||!!s.connection?.simulation
 $('screenShot').hidden=$('physical').disabled
 $('screenShot').disabled=monitoring||s.busy
 $('analyze').disabled=monitoring||s.busy||!meta
 $('scpi').disabled=meta?.source!=='DS1054Z'||$('physical').disabled
 if(!monitoring&&paused)togglePause()
 const limit=session.recording
 $('progress').value=limit?(limit.count?session.saved/limit.count:session.elapsed/limit.seconds):s.busy?s.progress:0
 if(!monitoring||!started)started=monitoring?Date.now()-session.elapsed*1000:0
 elapsed()
 statistics()
 
 $('connect').textContent=connected?'Disconnect':'Connect'
 $('capture').disabled=!active||s.busy||monitoring
 $('model').textContent=s.identity?.model||(connected?'Retrying':'Offline')
 $('model').classList.toggle('online',active)
 $('firmware').textContent=s.identity?.firmware||'Disconnected'
 $('logs').textContent=s.logs.slice().reverse().join('\n')
 $('ip').disabled=$('port').disabled=connected
}
async function refresh(){
 const s=await (await api('state')).json()
 status(s)
 if(s.frame&&s.frame!==meta?.id)render(await (await api('frame')).arrayBuffer())
}
$('unit').onchange=()=>{
 $('duration').hidden=$('unit').value==='count'
 $('count').hidden=!$('duration').hidden
}
function spec(){
 const channels=checked('channels')
 if(!channels.length)throw Error('Select at least one channel')
 const length=$('unit').value
 return {channels,[length]:+$(length).value,interval:+$('interval').value,start:+$('start').value,mode:$('mode').value}
}
$('capture').onclick=async()=>{
 $('capture').disabled=true
 try{await api('capture',spec())}finally{await refresh()}
}
$('connect').onclick=async()=>{
 try{
  if(state.connection)await api('disconnect',{})
  else await api('connect',{simulation:$('simulation').checked,ip:$('ip').value,port:+$('port').value})
 }finally{await refresh()}
}
$('simulation').onchange=async()=>{
 const desired=$('simulation').checked
 if(state.connection)await api('disconnect',{})
 await refresh()
 $('simulation').checked=desired
}
$('theme').onclick=()=>localStorage.theme=document.documentElement.classList.toggle('dark')?'dark':'light'
document.documentElement.classList.toggle('dark',localStorage.theme==='dark')
document.querySelectorAll('[data-fold]').forEach(b=>b.onclick=()=>{
 const id=b.dataset.fold
 if(id==='bottom'){$('bottom').querySelector('section').toggleAttribute('hidden');return}
 $(id).toggleAttribute('hidden')
 document.querySelector('.toolbar [data-fold='+id+']').hidden=!$(id).hidden
})
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close())
$('screenShot').onclick=async()=>{
 const r=await api('screenshot')
 const a=document.createElement('a')
 a.href=URL.createObjectURL(await r.blob())
 a.download='scope-'+Date.now()+'.png';a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
$('import').onclick=()=>$('file').click()
$('file').onchange=async()=>{
 const file=$('file').files[0]
 if(!file)return
 $('file').value=''
 await api('import',file)
 await refresh()
 reset()
}
$('export').onclick=()=>{
 if(!meta)return warn('Capture or import a waveform first')
 checks('exportChannels',meta.channels)
 $('last').value=meta.received
 if($('physical').disabled&&$('kind').value==='scope')$('kind').value='csv'
 $('kind').onchange()
 $('files').showModal()
}
$('kind').onchange=()=>$('csvOpts').hidden=$('kind').value!=='csv'
$('region').onchange=()=>$('range').hidden=$('region').selectedIndex!==2
$('save').onclick=()=>{
 const kind=$('kind').value
 if(kind==='measure'){saveMeasures();$('files').close();return}
 if(kind==='csv'&&meta.analysis==='Spectrum'&&$('region').selectedIndex===1)return warn('Return to waveform view for time-region export')
 if(['png','svg'].includes(kind)){
  Plotly.downloadImage($('plot'),{format:kind,filename:$('filename').value||'waveform-'+Date.now()})
  $('files').close();return
 }
 if(kind==='scope'){
  $('screenShot').click()
  $('files').close();return
 }
 const p=new URLSearchParams({kind,name:$('filename').value,relative:$('relative').value})
 const channels=checked('exportChannels')
 if(kind==='csv'&&!channels.length)return warn('Select an export channel')
 channels.forEach(ch=>p.append('channels',ch))
 if(kind==='csv'&&$('region').selectedIndex===1){
  const [a,b]=$('plot')._fullLayout.xaxis.range
  if(Math.max(a,b)<meta.first||Math.min(a,b)>meta.first+meta.duration)return warn('No samples in this view')
  p.set('left',Math.min(a,b));p.set('right',Math.max(a,b))
 }else if(kind==='csv'&&$('region').selectedIndex===2){
  if(!(+$('first').value>=1&&+$('first').value<=+$('last').value&&+$('last').value<=meta.received))return warn('Invalid sample range')
  p.set('first',$('first').value);p.set('last',$('last').value)
 }
 location.href='/api/export/'+meta.id+'?'+p
 $('files').close()
}
await refresh()
$('simulation').checked=state.connection?.simulation||false
$('ip').value=state.connection?.ip||state.ip
$('port').value=state.connection?.port||state.port

function elapsed(){
 const s=state.session
 const sec=started?(Date.now()-started)/1000:s.elapsed||0
 $('elapsed').textContent=(s.saved||0)+' saved · '+sec.toFixed(1)+' s'
 if(started&&s.recording?.seconds)$('progress').value=sec/s.recording.seconds
}
setInterval(elapsed,250)
function statistics(){
 if(!meta)return
 const s=state.session
 const items={'Memory depth':meta.depth==='AUTO'?'Auto':fmt(Number(meta.depth),'pts'),
 'Available':fmt(meta.available,'pts'),'Requested':meta.requested.toLocaleString(),
 'Transfer':fmt(meta.transfer,'s'),'LAN payload':fmt(meta.speed,'B/s'),
 'Refresh target':fmt(1/+$('interval').value,'Hz'),
 'Frame rate':s.frames>1?fmt((s.frames-1)/s.elapsed,'Hz'):'—',
 'Acquisition':meta.frozen?'Frozen':'Sequential'}
 $('info').innerHTML=Object.entries(items).map(([label,v])=>`<div><small>${label}</small>${v}</div>`).join('')
}
$('interval').onchange=statistics
for(const button of document.querySelectorAll('[data-tab]'))button.onclick=async()=>{
 for(const b of document.querySelectorAll('[data-tab]')){
  $(b.dataset.tab).hidden=b!==button
  b.classList.toggle('active',b===button)
 }
 if(button.dataset.tab==='library'){
  const files=await (await api('recordings')).json()
  $('library').textContent=Object.keys(files).length?'':'No recordings saved yet.'
  for(const [folder,names] of Object.entries(files)){
   const group=document.createElement('details'),title=document.createElement('summary')
   title.textContent=folder
   group.append(title)
   for(const name of names){
    const link=document.createElement('a')
    link.textContent=name
    link.href='/api/recordings/'+encodeURIComponent(folder)+'/'+encodeURIComponent(name)
    group.append(link)
   }
   $('library').append(group)
  }
 }
}
async function start(record){
 if(state.monitoring||state.busy){await api('stop',{});return}
 const recording=record?{[$('limitType').value]:+$('limit').value}:null
 await api('monitor',{spec:spec(),recording})
}
$('liveRange').onchange=()=>{
 $('liveHelp').textContent=$('liveRange').value==='display'
  ?'Normal mode reads all 1,200 display points while the scope runs. Trigger settings stay unchanged.'
  :'Use the selected mode and sample range. RAW temporarily stops the scope for each read.'
}
$('live').onclick=()=>{
 if(!state.monitoring&&!state.busy&&state.settings.trigger==='STOP'){
  $('liveRange').value='display'
  $('liveRange').onchange()
  $('resumeScope').showModal()
  return
 }
 return start(false)
}
$('resumeLive').onclick=async()=>{
 if(!state.identity||state.connection.simulation||state.monitoring||state.busy)return warn('Scope unavailable or busy')
 if($('liveRange').value==='display'){
  $('mode').value='NORM'
  $('unit').value='count'
  $('unit').onchange()
  $('start').value=1
  $('count').value=1200
 }
 const request=spec()
 $('resumeLive').disabled=true
 try{
  await api('change',{key:'action',value:'RUN'})
  await api('monitor',{spec:request})
  $('resumeScope').close()
 }finally{
  $('resumeLive').disabled=false
  await refresh()
 }
}
$('record').onclick=()=>start(true)
function togglePause(){
 paused=!paused
 $('pause').classList.toggle('active',paused)
 $('pause').innerHTML=icon(paused?'play':'pause')
 $('pause').title=paused?'Resume display':'Pause display'
}
$('pause').onclick=togglePause
function socket(){
 const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/api/ws')
 ws.binaryType='arraybuffer'
 ws.onmessage=e=>{
  if(typeof e.data==='string')status(JSON.parse(e.data))
  else pending=e.data
 }
 ws.onclose=()=>{warn('Dashboard connection lost. Reconnecting…');setTimeout(socket,2000)}
}
socket()
setInterval(()=>{
 if(!pending||paused||document.hidden)return
 const data=pending;pending=null
 render(data)
 statistics()
},100)

// The gutters resize adjacent panels while retaining room for the waveform.
for(const side of ['left','right','bottom']){
 const grip=document.createElement('div')
 grip.className='grip '+side
 grip.setAttribute('role','separator')
 grip.setAttribute('aria-label','Resize '+side+' panel')
 grip.setAttribute('aria-orientation',side==='bottom'?'horizontal':'vertical')
 $('scope').insertAdjacentElement('afterend',grip)
 grip.onpointerdown=e=>{
  grip.setPointerCapture(e.pointerId)
  const target=side==='bottom'?$('bottom').querySelector('section'):$(side)
  const start=target.getBoundingClientRect()
  grip.onpointermove=move=>{
   const style=document.querySelector('main').style
   if(side==='bottom'){
    target.style.height=Math.max(50,Math.min(innerHeight*.4,start.height+e.clientY-move.clientY))+'px'
    style.gridTemplateRows='minmax(430px,1fr) auto'
   }else{
    const w=start.width+(move.clientX-e.clientX)*(side==='left'?1:-1)
    style.setProperty('--'+side,Math.max(228,Math.min(w,innerWidth*.275))+'px')
   }
  }
  grip.onlostpointercapture=()=>grip.onpointermove=null
 }
}
