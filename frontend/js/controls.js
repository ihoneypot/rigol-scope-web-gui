import {$,all,api,checks} from './ui.js'

const options={
 kind:['Sine','Square','Triangle','Sawtooth','DC','PWM','Step','PID response','Damped','Noise'],
 type:['NORM','AVER','PEAK','HRES'],triggerType:['EDGE'],sweep:['AUTO','NORM','SING'],
 source:all.map(n=>'CHAN'+n),slope:['POS','NEG','RFAL'],enabled:['1','0'],invert:['1','0'],
 coupling:['DC','AC','GND'],bandwidth:['20M','OFF'],
 probe:[.01,.02,.05,.1,.2,.5,1,2,5,10,20,50,100,200,500,1000],
 channel:all
}
const labels={
 kind:'Signal',frequency:'Frequency (Hz)',amplitude:'Amplitude (V)',offset:'Offset (V)',phase:'Phase (°)',
 duty:'Duty (%)',noise:'Noise σ (V)',rate:'Rate (Sa/s)',type:'Acquisition',depth:'Memory depth',
 timebase:'Time / div (s)',horizontal:'Offset (s)',sweep:'Mode',triggerType:'Type',source:'Source',
 slope:'Edge',level:'Level (V)',enabled:'Enabled',scale:'Volts / div',probe:'Probe (×)',
 coupling:'Coupling',bandwidth:'Bandwidth',invert:'Inverted',channel:'Channel'
}
const names={POS:'Rising',NEG:'Falling',RFAL:'Either',NORM:'Normal',AVER:'Average',PEAK:'Peak',HRES:'High res',SING:'Single',AUTO:'Auto','20M':'20 MHz'}
function field(key,val){
 if(key==='probe')val=+val
 const choices=options[key]
 if(choices&&typeof val==='string'&&!/^[a-zA-Z0-9 .+-]+$/.test(val))val='Unknown'
 const label=v=>['enabled','invert'].includes(key)?(+v?'Yes':'No'):names[v]||v
 const input=choices?`<select id="c-${key}">${[...new Set([...choices,val])].map(v=>`<option value="${v}" ${v===val?'selected':''}>${label(v)}</option>`).join('')}</select>`:
 `<input type="number" id="c-${key}" step="any" value="${val}">`
 return `<label>${labels[key]}${input}</label>`
}
function section(title,html,open=false){
 return `<details ${open?'open':''}><summary>${title}</summary><section>${html}</section></details>`
}
let ch=1, cached='', lastDevice=null
export function controls(state,force=false){
 const s=state.settings
 $('trigger').textContent=state.identity?(s.trigger==='SIM'?'Simulated input':'Trigger · '+s.trigger):'Disconnected'
 $('sync').disabled=!state.identity||state.monitoring
 const key=JSON.stringify({...s,trigger:null})
 if(!force&&key===cached)return
 cached=key
 const box=$('controls')
 const opened=Array.from(box.querySelectorAll('details'),d=>d.open)
 box.replaceChildren()
 if(!state.identity){lastDevice=null;return}
 const changed=lastDevice!==state.identity.serial
 lastDevice=state.identity.serial
 const fields=(obj,keys)=>keys.map(k=>field(k,obj[k])).join('')
 const chan=field('channel',ch)
 if(s.signals){
  const signal=s.signals[ch]
  box.innerHTML=section('Signal generator',chan+fields(signal,Object.keys(signal))+field('rate',s.rate)+
   '<button class="primary wide" id="applySim">Apply signal</button>',true)
  box.querySelector('section').insertAdjacentHTML('beforeend','<button class="wide" id="pidExample">Load PID example</button>')
  $('pidExample').onclick=async()=>{
   for(const [channel,kind] of [[1,'Step'],[2,'PID response']]){
    await api('change',{channel,rate:200000,signal:{kind,noise:0,frequency:2000,amplitude:1}})
   }
   for(const el of $('channels').querySelectorAll('input'))el.checked=+el.value<=2
   $('unit').value='count';$('unit').onchange()
   $('start').value=1;$('count').value=1200;$('mode').value='NORM'
   $('analysisKind').value='PID'
   $('capture').click()
  }
  $('applySim').onclick=async()=>{
   const signalData={}
   for(const k of Object.keys(signal))signalData[k]=k==='kind'?$('c-kind').value:+$('c-'+k).value
   await api('change',{channel:ch,signal:signalData,rate:+$('c-rate').value})
   $('capture').click()
  }
 }else{
  if(changed)checks('channels',all)
  if(changed)for(const input of $('channels').querySelectorAll('input'))input.checked=s.channels[input.value].enabled==='1'
  const n=Object.values(s.channels).filter(c=>c.enabled==='1').length
  const base=n<=1?12000:n===2?6000:3000
  options.depth=['AUTO',...[1,10,100,1000,2000].map(i=>String(base*i))]
  const buttons={RUN:'Run',STOP:'Stop',SING:'Single',AUT:'Auto setup'}
  box.innerHTML='<div class="row">'+Object.entries(buttons).map(([v,text])=>`<button data-action="${v}">${text}</button>`).join('')+'</div>'+
   section('Acquisition settings',fields(s,['type','depth','timebase','horizontal']),true)+
   section('Channel settings',chan+fields(s.channels[ch],Object.keys(s.channels[ch])))+
   section('Trigger',fields(s,['triggerType','sweep','source','slope','level'].filter(key=>key in s)))
  const change=async body=>{
   try{await api('change',body)}
   finally{controls(await (await api('state')).json(),true)}
  }
  for(const b of box.querySelectorAll('button'))b.onclick=()=>change({key:'action',value:b.dataset.action})
  for(const el of box.querySelectorAll('input,select')){
   const key=el.id.slice(2)
   if(['source','level','slope'].includes(key))el.disabled=s.triggerType!=='EDGE'
   el.onchange=()=>change({key,value:el.value,channel:key in s.channels[ch]?ch:null})
  }
 }
 if(!changed)box.querySelectorAll('details').forEach((el,i)=>el.open=opened[i])
 $('c-channel').onchange=()=>{ch=+$('c-channel').value;controls(state,true)}
}
$('sync').onclick=async()=>{await api('settings',{});controls(await (await api('state')).json(),true)}
