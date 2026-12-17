export const $=id=>document.getElementById(id)
export const colors=['','#ffd23f','#14d7e9','#ff58c7','#548bff']
export const all=[1,2,3,4]
export function checks(id,channels){
 $(id).innerHTML=channels.map(ch=>`<label style="--c:${colors[ch]}"><input type="checkbox" checked value="${ch}">CH${ch}</label>`).join('')
}
export const checked=id=>Array.from($(id).querySelectorAll('input:checked'),el=>+el.value)
const paths={
 cursors:'M7 3v18M17 3v18M3 8h18M3 16h18',
 play:'M6 3l14 9-14 9Z',pause:'M8 5v14M16 5v14',record:'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 terminal:'M4 5l7 7-7 7m9 0h7',stop:'M5 5h14v14H5Z',
 moon:'M20 14A9 9 0 0 1 10 3a9 9 0 1 0 10 11Z',
 sliders:'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M7 4h4v4H7zM13 10h4v4h-4zM7 16h4v4H7z',
 left:'M4 3h16v18H4zM9 3v18',right:'M4 3h16v18H4zM15 3v18',
 camera:'M3 6h5l2-3h4l2 3h5v14H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
 wave:'M2 12h5l3-9 4 18 3-9h5', zoom:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6M7 10h6m-3-3v6',
 pan:'M12 2v20M2 12h20M9 5l3-3 3 3M5 9l-3 3 3 3m14-6 3 3-3 3M9 19l3 3 3-3',
 reset:'M4 10a8 8 0 1 1 1 7M4 4v6h6',grid:'M3 3h18v18H3zM9 3v18M15 3v18M3 9h18M3 15h18',
 expand:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
 meter:'M3 18a10 10 0 1 1 18 0H3zM12 15l5-6M6 13h1m5-6v1',
 file:'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6m-6 4h6',
 download:'M4 16v5h16v-5M12 3v13m-5-5 5 5 5-5',upload:'M4 16v5h16v-5M12 16V3L7 8m5-5 5 5',
 down:'M6 9l6 6 6-6',close:'M6 6l12 12M18 6 6 18'
}
export function icon(name){
 return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`
}
export function icons(){
 document.querySelectorAll('[data-i]').forEach(el=>{
  el.insertAdjacentHTML('afterbegin',icon(el.dataset.i))
  if(el.title) el.setAttribute('aria-label',el.title)
 })
}
let timer
export function warn(text){
 $('notice').textContent=text
 $('notice').hidden=false
 $('notice').showPopover?.()
 clearTimeout(timer)
 timer=setTimeout(()=>{$('notice').hidePopover?.();$('notice').hidden=true},6500)
}
export async function api(path,body){
 const file=body instanceof File
 const r=await fetch('/api/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':file?'text/csv':'application/json'},body:file?body:JSON.stringify(body)})
 if(!r.ok){
  const msg=(await r.json()).detail
  throw Error(typeof msg==='string'?msg:msg.map(e=>e.loc.slice(1).join('.')+' '+e.msg).join(', '))
 }
 return r
}
export function fmt(v,unit=''){
 if(!Number.isFinite(v))return '—'
 let [factor,prefix]=[[1e9,'G'],[1e6,'M'],[1e3,'k'],[1,''],[.001,'m'],[1e-6,'µ'],[1e-9,'n']].find(([n])=>Math.abs(v)>=n*.999999)||[1,'']
 if(unit==='V' && Math.abs(v)<.001 && v) [factor,prefix]=[.001,'m']
 if(unit==='%'||unit==='°')[factor,prefix]=[1,'']
 return +(v/factor).toPrecision(4)+' '+prefix+unit
}
