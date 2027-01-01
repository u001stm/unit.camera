const key=location.hash.slice(1), grid=document.querySelector('main'), dialog=document.querySelector('dialog'), msg=document.querySelector('#status'), save=document.querySelector('#save')
history.replaceState(null,'','/')
navigator.serviceWorker?.register('/sw.js')
let ids=[], main=null, locked=false, alive=true, first=true, dirty=false
const cards=new Map()
function clearAll(){
 alive=false
 dialog.close()
 dialog.querySelector('img').removeAttribute('src')
 for(const {im} of cards.values()) URL.revokeObjectURL(im.src)
 cards.clear()
 grid.replaceChildren()
 msg.textContent='Сеанс закрыт'
 save.disabled=true
}
window.onpagehide=clearAll
// Check revocation independently of pending image downloads.
async function heartbeat(){
 if(!alive)return
 try{
  const r=await fetch('/gallery',{headers:{Authorization:'Bearer '+key},signal:AbortSignal.timeout(2500)})
  if(!r.ok)throw Error()
  await r.json()
  setTimeout(heartbeat,800)
 }catch{clearAll()}
}
dialog.querySelector('button').onclick=()=>dialog.close()
async function get(path,body){
 const r=await fetch(path,{headers:{Authorization:'Bearer '+key},method:body?'POST':'GET',body})
 if(!r.ok || !alive) throw Error()
 return r
}
function render(){
 save.disabled=locked||ids.length!==3||!ids.includes(main)
 for(const [id,{pick,star}] of cards){
  const yes=ids.includes(id)
  pick.className=yes?'on':''
  pick.disabled=locked||(!yes&&ids.length===3)
  star.disabled=locked||!yes
  star.className=main===id?'on':''
 }
 if(dirty)save.textContent='Сохранить';if(alive)msg.textContent=locked?'Подтверждено':ids.length+' / 3'+(dirty?' · изменения':'')
}
async function poll(){
 try{
  const g=await (await get('/gallery')).json()
  if(!alive)return
  if((first||g.confirmed)&&g.choice)({ids,main}=g.choice)
  first=false
  locked=!!g.confirmed
  for(const id of g.frames){
   if(cards.has(id))continue
   const im=new Image(), box=document.createElement('article'),pick=document.createElement('button'),star=document.createElement('button')
   const b=await (await get('/'+id)).blob()
   if(!alive)return
   im.src=URL.createObjectURL(b)
   im.onclick=()=>{dialog.querySelector('img').src=im.src;dialog.showModal()}
   pick.textContent='№ '+(cards.size+1)
   star.textContent='★ Главный'
   pick.onclick=()=>{ids=ids.includes(id)?ids.filter(i=>i!==id):ids.concat(id);if(!ids.includes(main))main=null;dirty=true;render()}
   star.onclick=()=>{main=id;dirty=true;render()}
   cards.set(id,{im,pick,star})
   box.append(im,pick,star)
   grid.append(box)
  }
  render()
  setTimeout(poll,170)
 }catch{clearAll()}
}
save.onclick=async()=>{
 try{await get('/gallery',JSON.stringify({ids,main}));dirty=false;save.textContent='Сохранено'}
 catch{clearAll()}
}
if(key){poll();setTimeout(heartbeat,800)}else clearAll()
// A new fragment in the same tab must drop the previous document and its key.
window.addEventListener('hashchange',()=>{ clearAll(); location.reload() })
