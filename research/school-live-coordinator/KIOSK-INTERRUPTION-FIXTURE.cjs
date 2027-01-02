// Deterministic, source-invariant host JS fixture. No network, real DOM, Android, or device claim.
function run(source) {
  const eq=(a,b,message)=>{if(JSON.stringify(a)!==JSON.stringify(b))throw Error(message+": "+JSON.stringify(a)+" != "+JSON.stringify(b))};
  const settled=async()=>{for(let i=0;i<60;i++)await Promise.resolve()};
  const choice={ids:["A1","A2","A3"],main:"A2"};
  function controller(server,session,interruption=null){
    let nextId=0,reloadCount=0,postCount=0,failNext=null,revoked=0;
    const queue=[],handlers={},aKey=session==="A"?"dummy-A":"dummy-B";
    const element=()=>({children:[],textContent:"",className:"",disabled:false,src:"",append(...x){this.children.push(...x)},replaceChildren(){this.children=[]},removeAttribute(n){delete this[n]}});
    const grid=element(),status=element(),save=element(),dialog=element(),dialogImg=element(),dialogButton=element();
    dialog.close=()=>{};dialog.showModal=()=>{};dialog.querySelector=s=>s==="img"?dialogImg:dialogButton;
    const document={querySelector:s=>({main:grid,dialog,"#status":status,"#save":save})[s],createElement:element};
    const window={addEventListener:(event,f)=>handlers[event]=f,onpagehide:null};
    const location={hash:"#"+aKey,reload:()=>{reloadCount++}};
    const history={replaceState:()=>{location.hash=""}};
    const navigator={};
    const URL={createObjectURL:()=>("blob:dummy-"+(++nextId)),revokeObjectURL:()=>{revoked++}};
    const AbortSignal={timeout:()=>({})};const Image=function(){return element()};
    const setTimeout=(f,ms)=>{queue.push({f,ms});return queue.length};
    const response=(data,ok=true)=>({ok,json:async()=>JSON.parse(JSON.stringify(data)),blob:async()=>({dummy:true})});
    const fetch=async(path,opt={})=>{
      if(opt.headers?.Authorization!=="Bearer "+aKey || server.active!==session)return response({},false);
      if(path!=="/gallery")return response({});
      if(opt.method==="POST") {
        postCount++;
        server.choice=JSON.parse(opt.body);
        if(interruption==="lostSaveAcknowledgement")throw Error("simulated post-commit response loss");
        return response({});
      }
      if(failNext){failNext=null;throw Error("simulated transient heartbeat failure")}
      return response({frames:server.frames,choice:server.choice,confirmed:!!server.confirmed});
    };
    const expose=new Function("document","location","history","navigator","window","URL","AbortSignal","Image","setTimeout","fetch",source+"\nreturn {cards,choose(){for(const id of ['A1','A2','A3'])cards.get(id).pick.onclick();cards.get('A2').star.onclick()},state(){return {ids:[...ids],main,alive,locked}}};");
    const page=expose(document,location,history,navigator,window,URL,AbortSignal,Image,setTimeout,fetch);
    return {
      page,grid,status,save,window,
      inspect:()=>({cards:page.cards.size,cardIds:[...page.cards.keys()],saveDisabled:!!save.disabled,saveText:save.textContent,status:status.textContent,state:page.state(),posts:postCount,serverChoice:server.choice,revokedBlobs:revoked,reloadCount}),
      async heartbeat(fail=false){if(fail)failNext=true;const ix=queue.findIndex(x=>x.ms===800);if(ix<0)throw Error("heartbeat not queued");await queue.splice(ix,1)[0].f();await settled()},
      async saveChoice(){await save.onclick();await settled()},
      hide:()=>window.onpagehide({persisted:true})
    }
  }
  const newA=()=>({active:"A",frames:["A1","A2","A3"],choice:null,confirmed:false});
  const blank=(c)=>{eq(c.cards,0,"cards cleared");eq(c.saveDisabled,true,"save disabled");eq(c.status,"Сеанс закрыт","closed text");eq(c.state.alive,false,"session not alive")};
  return (async()=>{
    const results=[];
    const cleanServer=newA(),clean=controller(cleanServer,"A");await settled();clean.page.choose();await clean.saveChoice();const cleanState=clean.inspect();eq(cleanState.posts,1,"one save");eq(cleanState.serverChoice,choice,"durable clean choice");eq(cleanState.cards,3,"clean cards remain");eq(cleanState.saveText,"Сохранено","clean save acknowledgement");results.push({case:"clean-save",outcome:cleanState});
    const lostHeartbeat=newA(),h=controller(lostHeartbeat,"A");await settled();h.page.choose();await h.heartbeat(true);const hs=h.inspect();blank(hs);eq(hs.posts,0,"no POST");eq(hs.serverChoice,null,"draft not durable");results.push({case:"transient-heartbeat-after-choice-before-save",outcome:hs});
    const lostAck=newA(),l=controller(lostAck,"A","lostSaveAcknowledgement");await settled();l.page.choose();await l.saveChoice();const ls=l.inspect();blank(ls);eq(ls.posts,1,"one POST");eq(ls.serverChoice,choice,"save already durable");const reopen=controller(lostAck,"A");await settled();const rs=reopen.inspect();eq(rs.state.ids,choice.ids,"same authorized session restores saved IDs");eq(rs.state.main,choice.main,"same authorized session restores main");eq(rs.posts,0,"read-only reconciliation, no repeat POST");results.push({case:"post-commit-response-loss",outcome:ls,freshAuthorizedRead:rs});
    const hidden=newA(),x=controller(hidden,"A");await settled();x.page.choose();x.hide();await settled();const xs=x.inspect();blank(xs);eq(xs.posts,0,"no POST on pagehide");results.push({case:"simulated-persisted-pagehide",outcome:xs});
    const realHandover=newA(),z=controller(realHandover,"A");await settled();z.page.choose();await z.saveChoice();realHandover.active="B";await z.heartbeat();const zs=z.inspect();blank(zs);const b=controller({active:"B",frames:["B1"],choice:null,confirmed:false},"B");await settled();const bs=b.inspect();eq(bs.cardIds,["B1"],"new pupil only");eq(bs.state.ids,[],"no A selection in B");results.push({case:"deliberate-A-revocation-B-new-session",outcome:zs,newSession:bs});
    return {scope:"mocked DOM/fetch/timers, executed pinned unmodified p0/ui.js, not physical tablet, actual HTTP, user seconds or Android lifecycle",source_ref:"7f698ad790c2f7cec15d1770e9c37947dadaf766",verified_cases:results.length,results}
  })()
}
if(typeof module!== "undefined") {
  module.exports={run};
  if(require.main===module)run(require("node:fs").readFileSync(process.argv[2],"utf8")).then(x=>console.log(JSON.stringify(x,null,2))).catch(e=>{console.error(e);process.exitCode=1});
}
