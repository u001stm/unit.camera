(() => {
'use strict';
const M=CaptureModel,$=id=>document.getElementById(id),KEY='unit.capture.synthetic.v1';
let state,storageOK=true,role='student',activeZoom=null,formPending=null,toastTimer=0;
try{state=M.load(localStorage.getItem(KEY));localStorage.setItem(KEY,JSON.stringify(state))}catch{state=M.initial();storageOK=false}
function save(){try{localStorage.setItem(KEY,JSON.stringify(state));storageOK=true}catch{storageOK=false}const label=$('localStatus');label.classList.toggle('error-state',!storageOK);label.lastChild.textContent=storageOK?'Локально':'Не сохранено'}
function latest(){try{const raw=localStorage.getItem(KEY);if(raw){const next=M.load(raw);if(next.revision>=state.revision)state=next}}catch{}}
function mutate(fn){latest();const result=fn(state);save();return result}
function toast(message){$('toast').textContent=message;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,3400)}
function setText(id,s){$(id).textContent=s}
function fixture(frame){
 const v=frame.variant||0, palettes=[['#d9dde4','#b9c2ce','#51667e','#7a8ea2'],['#e4e3df','#c6c1b7','#53585d','#858e91'],['#d9e1e0','#bcccca','#56786f','#87a29a'],['#dee2eb','#c1cadc','#435873','#7287a1'],['#e9dfdb','#d6bcb7','#835959','#b38b82'],['#d9dce5','#bac2d5','#656079','#938ca4'],['#e4e2dc','#cbc9bf','#65695a','#9a9e89'],['#dce1e6','#b9c4d1','#5d6b82','#8d99ac'],['#e3e5e4','#c5cecd','#456668','#80a0a0'],['#e8e0dd','#d6c6c0','#745f59','#a68e83'],['#d8dbe3','#b8c0d1','#343f56','#687991'],['#e2e2e8','#c9c8d5','#66637b','#9691a7']][v%12];
 const [a,b,c,d]=palettes, dx=[-13,9,-5,12,-17,5,15,-6,6,-8,13,0][v%12], turn=[-5,4,0,2,-3,5,-5,3,-1,2,5,0][v%12], prefix='p'+frame.id.replace(/[^a-zA-Z0-9]/g,'');
 // Original geometric, non-identifying silhouette. No photographed or generated person.
 return '<svg viewBox="0 0 320 400" role="img" aria-label="Синтетический условный портрет" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="'+prefix+'a" x1="0" x2="1" y1="0" y2="1"><stop stop-color="'+a+'"/><stop offset="1" stop-color="'+b+'"/></linearGradient><linearGradient id="'+prefix+'b" x1="0" x2="1"><stop stop-color="'+c+'"/><stop offset="1" stop-color="'+d+'"/></linearGradient></defs><rect width="320" height="400" fill="url(#'+prefix+'a)"/><ellipse cx="160" cy="151" rx="118" ry="132" fill="#fff" opacity=".14"/><g transform="translate('+dx+' 0) rotate('+turn+' 160 222)"><path d="M50 400v-62c8-55 45-84 85-96h50c40 12 77 41 85 96v62z" fill="url(#'+prefix+'b)"/><path d="M137 217h46v40l-23 20-23-20z" fill="#b09c91"/><path d="M117 249l43 25-26 22-38-36zm86 0l-43 25 26 22 38-36z" fill="#e9e7e3" opacity=".92"/><path d="M99 113c0-42 24-70 61-70s61 28 61 70v44c0 49-25 80-61 80s-61-31-61-80z" fill="#c9b7ae"/><path d="M97 128c-5-58 20-90 64-90s67 35 61 90l-20-32-35 14-33-10-18 30z" fill="#56535a"/><path d="M159 238v33" stroke="#93857d" opacity=".3"/><path d="M160 294v106" stroke="#fff" opacity=".11" stroke-width="2"/></g><rect x="13" y="13" width="294" height="374" rx="4" fill="none" stroke="#fff" opacity=".5"/><text x="23" y="373" font-family="Arial,sans-serif" font-size="11" letter-spacing="2" fill="#fff" opacity=".85">DEMO / '+String(v+1).padStart(2,'0')+'</text></svg>';
}
function makeFrame(f,q){
 const b=document.createElement('button');b.type='button';b.className='frame';b.dataset.frame=f.id;b.setAttribute('aria-label','Кадр '+f.id.split('-').pop());b.setAttribute('aria-pressed',String(q.selected===f.id));b.disabled=q.status!=='draft';
 const art=document.createElement('span');art.className='art';art.innerHTML=fixture(f);art.setAttribute('aria-hidden','true');
 const meta=document.createElement('span');meta.className='frame-meta';const id=document.createElement('span');id.textContent=f.id.split('-').pop();const dot=document.createElement('span');dot.className='selected-dot';dot.setAttribute('aria-hidden','true');meta.append(id,dot);b.append(art,meta);
 b.addEventListener('click',()=>{if(M.active(state)?.selected===f.id){openZoom(f);return}try{mutate(s=>M.choose(s,f.id));renderStudent(false)}catch(err){toast(err.message)}});
 return b
}
function renderStudent(resetFields=true){
 const q=M.active(state),all=q?.frames||[],selected=all.find(f=>f.id===q.selected),done=q.status==='queued',cancelled=q.status==='cancelled';
 setText('sessionLabel','СЕССИЯ '+q.id);setText('photoCount',String(all.length).padStart(2,'0'));$('galleryEmpty').hidden=all.length>0;$('gallery').replaceChildren(...all.map(f=>makeFrame(f,q)));
 const visual=$('selectedVisual');if(selected)visual.innerHTML=fixture(selected);else{visual.replaceChildren();const span=document.createElement('span');span.textContent='Твой кадр';visual.append(span)}
 $('zoomSelected').hidden=!selected;setText('selectedHint',selected?'Кадр '+selected.id.split('-').pop()+' выбран. Нажми ещё раз для обзора.':'Выбери один кадр.');
 $('studentForm').hidden=done||cancelled;$('successPanel').hidden=!done;$('reviewButton').disabled=!selected||done||cancelled;
 if(resetFields){$('firstName').value=q.firstName||'';$('lastName').value=q.lastName||'';$('formError').hidden=true}
 if(cancelled)setText('selectedHint','Сессия отменена. Обратись к фотографу.');
}
function renderOperator(){
 const q=M.active(state),records=M.rows(state);setText('operatorSession',q.id);setText('operatorFrameCount',String(q.frames.length));setText('queueCount',String(records.length).padStart(2,'0'));setText('queueBadge',records.length+' в очереди');setText('operatorState',q.status==='queued'?'Выбор сохранён':q.status==='cancelled'?'Отменена':'В процессе');
 for(const id of ['receiveOne','receiveSix','retryFrame'])$(id).disabled=q.status!=='draft';$('retryFrame').disabled||=q.frames.length===0;$('nextSession').disabled=q.status==='draft';$('cancelSession').disabled=q.status==='cancelled';$('openStudent').disabled=q.status==='cancelled';
 for(const b of document.querySelectorAll('[data-network]'))b.setAttribute('aria-pressed',String(b.dataset.network===state.network));const list=$('queueList');list.replaceChildren();
 if(!records.length){const empty=document.createElement('div');empty.className='queue-empty';empty.textContent='Пока нет подтверждённых выборов.';list.append(empty)}
 for(const row of records){const line=document.createElement('div');line.className='queue-row';const mini=document.createElement('div');mini.className='mini';const q=state.sessions.find(s=>s.id===row.session_id),f=q.frames.find(f=>f.id===row.frame_id);mini.innerHTML=fixture(f);mini.setAttribute('aria-hidden','true');const info=document.createElement('div');const strong=document.createElement('strong');strong.textContent=row.first_name+' '+row.last_name;const small=document.createElement('small');small.textContent=row.session_id+' · '+row.jpeg_name;info.append(strong,small);const st=document.createElement('span');st.className='queue-state';const stages={selected:'Выбран',raw_local:'RAW локально',rendered:'Проявлен · ретушь демо',verified_jpeg:'JPEG проверен (демо)',queued_yandex:state.network==='offline'?'Ждёт сеть · Яндекс':'Очередь Яндекс',mock_done:'Яндекс · демо готово'};st.classList.toggle('mock-done',row.pipeline_stage==='mock_done');st.textContent=stages[row.pipeline_stage]||'Выбран';line.append(mini,info,st);list.append(line)}
 $('exportJson').disabled=!records.length;$('exportCsv').disabled=!records.length;
}
for(const b of document.querySelectorAll('[data-network]'))b.addEventListener('click',()=>{mutate(s=>M.setNetwork(s,b.dataset.network));renderOperator()});
setInterval(()=>{latest();if(M.tickPipeline(state)){save();if(role==='photographer')renderOperator()}},500);
function render(resetFields=true){renderStudent(resetFields);renderOperator()}
function setRole(next){latest();role=next;$('studentView').hidden=next!=='student';$('photographerView').hidden=next!=='photographer';$('studentRole').setAttribute('aria-pressed',String(next==='student'));$('photographerRole').setAttribute('aria-pressed',String(next==='photographer'));render();window.scrollTo(0,0)}
$('studentRole').onclick=()=>setRole('student');$('photographerRole').onclick=()=>setRole('photographer');$('openStudent').onclick=()=>setRole('student');
function draft(){try{mutate(s=>{const q=M.active(s);if(q.status==='draft'){q.firstName=$('firstName').value;q.lastName=$('lastName').value;s.revision++}})}catch{}}
$('firstName').addEventListener('input',draft);$('lastName').addEventListener('input',draft);
$('studentForm').onsubmit=e=>{e.preventDefault();try{latest();const validated=M.validate(state,$('firstName').value,$('lastName').value),q=M.active(state),f=q.frames.find(x=>x.id===q.selected);formPending={session:q.id,frame:f.id,...validated};$('formError').hidden=true;$('confirmPreview').innerHTML=fixture(f);setText('confirmName',validated.first+' '+validated.last);setText('confirmPhoto','Кадр '+f.id);$('duplicateNotice').hidden=!validated.duplicate;$('confirmDialog').showModal()}catch(err){setText('formError',err.message);$('formError').hidden=false}};
$('confirmCancel').onclick=()=>{formPending=null;$('confirmDialog').close()};$('confirmDialog').addEventListener('cancel',()=>formPending=null);
$('confirmSave').onclick=()=>{if(!formPending)return;try{const pending=formPending;mutate(s=>{const q=M.active(s);if(q.id!==pending.session||q.selected!==pending.frame)throw Error('Сессия изменилась. Проверь выбор ещё раз.');return M.submit(s,pending.first,pending.last,pending.duplicate)});formPending=null;$('confirmDialog').close();render();toast('Выбор добавлен в локальную очередь.')}catch(err){formPending=null;$('confirmDialog').close();setText('formError',err.message);$('formError').hidden=false}};
$('editChoice').onclick=()=>{try{mutate(M.edit);render();toast('Можно изменить кадр или имя.')}catch(err){toast(err.message)}};
function ingest(count){try{let result;mutate(s=>{for(let i=0;i<count;i++)result=M.receive(s)});render();setText('operatorMessage',count===1?'Получен '+result.id+' · синтетический JPEG.':'Получено '+count+' новых кадров.');toast(count===1?'Новый кадр принят.':count+' кадров добавлено.')}catch(err){setText('operatorMessage',err.message)}}
$('receiveOne').onclick=()=>ingest(1);$('receiveSix').onclick=()=>ingest(6);$('retryFrame').onclick=()=>{try{const q=M.active(state),last=q.frames.at(-1);if(!last)return;const r=mutate(s=>M.receive(s,last.id));render();setText('operatorMessage',r.duplicate?'Повтор '+r.id+' пропущен. Дубликат не добавлен.':'Кадр получен.')}catch(err){setText('operatorMessage',err.message)}};
$('nextSession').onclick=()=>{try{mutate(M.start);render();setText('operatorMessage','Новая сессия готова. Снимай кадры.')}catch(err){setText('operatorMessage',err.message)}};
$('cancelSession').onclick=()=>{if(!window.confirm('Отменить текущую демонстрационную сессию? Она не попадёт в экспорт.'))return;try{mutate(M.cancel);render();setText('operatorMessage','Текущая сессия отменена. Можно начать следующую.')}catch(err){setText('operatorMessage',err.message)}};
function download(name,text,type){const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1500)}
$('exportJson').onclick=()=>{latest();download('unit-capture-mock.json',JSON.stringify(M.manifest(state),null,2),'application/json');setText('exportStatus','JSON сформирован · '+M.rows(state).length+' записей. Ничего не отправлено.')};
$('exportCsv').onclick=()=>{latest();download('unit-capture-mock.csv','\ufeff'+M.csv(state),'text/csv;charset=utf-8');setText('exportStatus','CSV сформирован · '+M.rows(state).length+' записей. Ничего не отправлено.')};
let zoom=1,tx=0,ty=0,pinch=null,drag=null;const points=new Map(),stage=$('zoomStage');
function applyZoom(){zoom=Math.max(1,Math.min(4,zoom));const a=$('zoomArt'),maxX=(zoom-1)*a.offsetWidth/2,maxY=(zoom-1)*a.offsetHeight/2;tx=Math.max(-maxX,Math.min(maxX,tx));ty=Math.max(-maxY,Math.min(maxY,ty));a.style.transform='translate('+tx+'px,'+ty+'px) scale('+zoom+')';setText('zoomReset',zoom.toFixed(1).replace('.0','')+'×');$('zoomOut').disabled=zoom<=1;$('zoomIn').disabled=zoom>=4}
function resetZoom(){zoom=1;tx=0;ty=0;points.clear();pinch=null;drag=null;applyZoom()}
function openZoom(f){activeZoom=f.id;setText('zoomLabel','Кадр '+f.id.split('-').pop());$('zoomArt').innerHTML=fixture(f);$('zoomDialog').showModal();resetZoom();$('zoomChoose').disabled=M.active(state).status!=='draft'}
$('zoomSelected').onclick=()=>{const q=M.active(state),f=q.frames.find(f=>f.id===q.selected);if(f)openZoom(f)};
$('zoomClose').onclick=()=>$('zoomDialog').close();$('zoomDialog').addEventListener('close',()=>{activeZoom=null;resetZoom()});$('zoomReset').onclick=resetZoom;$('zoomIn').onclick=()=>{zoom+=.5;applyZoom()};$('zoomOut').onclick=()=>{zoom-=.5;applyZoom()};
$('zoomChoose').onclick=()=>{if(!activeZoom)return;try{mutate(s=>M.choose(s,activeZoom));$('zoomDialog').close();renderStudent(false)}catch(err){toast(err.message)}};
const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
stage.addEventListener('pointerdown',e=>{stage.setPointerCapture(e.pointerId);points.set(e.pointerId,{x:e.clientX,y:e.clientY});if(points.size===2){const [a,b]=[...points.values()];pinch={d:distance(a,b),z:zoom};drag=null}else if(points.size===1)drag={x:e.clientX,y:e.clientY,tx,ty}});
stage.addEventListener('pointermove',e=>{if(!points.has(e.pointerId))return;points.set(e.pointerId,{x:e.clientX,y:e.clientY});if(points.size===2&&pinch?.d>0){const [a,b]=[...points.values()];zoom=pinch.z*distance(a,b)/pinch.d;applyZoom()}else if(points.size===1&&drag){tx=drag.tx+e.clientX-drag.x;ty=drag.ty+e.clientY-drag.y;applyZoom()}});
function endPointer(e){points.delete(e.pointerId);pinch=null;drag=null;if(points.size===1){const a=[...points.values()][0];drag={x:a.x,y:a.y,tx,ty}}}
stage.addEventListener('pointerup',endPointer);stage.addEventListener('pointercancel',endPointer);stage.addEventListener('wheel',e=>{e.preventDefault();zoom+=e.deltaY<0?.15:-.15;applyZoom()},{passive:false});
addEventListener('storage',e=>{if(e.key===KEY){const prior=state.currentId;latest();if(prior!==state.currentId&&$('zoomDialog').open)$('zoomDialog').close();render()}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden){latest();render()}});
if('serviceWorker'in navigator&&location.protocol!=='file:')navigator.serviceWorker.register('sw.js').catch(()=>{});
save();render();
})();
