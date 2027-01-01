#!/usr/bin/env python3
"""Separate preview and master admission credits. Same transport/receipt code and fixtures."""
from bridge_lab import *
def run_arm_separate(root,frames,allmeta,mode,rate,cadence,rep,limit,master_limit=128):
    n=len(frames); meta={k:allmeta[k] for fr in frames for k in (fr["master"],fr["preview"])}
    active=[]; todo=queue.Queue(maxsize=limit); captured={}; admission={}; marks={}; first_request={}; master_requests=[]; admitted=0
    peak=rss_kib(); qmax=0; preview_qmax=0; master_qmax=0; blocked=0; start=time.monotonic()
    receiver=Receiver(root,meta)
    try:
        with Bridge(meta,rate) as bridge:
            def produce():
                nonlocal blocked
                for i,fr in enumerate(frames):
                    target=start+i*cadence
                    time.sleep(max(0,target-time.monotonic()))
                    captured[fr["frame"]]=time.monotonic()
                    if todo.full(): blocked+=1
                    todo.put(fr)
            th=threading.Thread(target=produce);th.start()
            complete=0
            while complete<2*n:
                while len(active)<master_limit and sum('preview' not in a['done'] for a in active)<limit:
                    try:fr=todo.get_nowait()
                    except queue.Empty:break
                    active.append({"fr":fr,"done":set()})
                    admission[fr["frame"]]=time.monotonic();admitted+=1
                if not active:
                    time.sleep(.001);continue
                qmax=max(qmax,len(active)+todo.qsize()); preview_qmax=max(preview_qmax,sum("preview" not in a["done"] for a in active)+todo.qsize()); master_qmax=max(master_qmax,sum("master" not in a["done"] for a in active))
                if mode=="priority":
                    selected=next((a for a in active if "preview" not in a["done"]),active[0])
                    kind="preview" if "preview" not in selected["done"] else "master"
                else:
                    selected=active[0];kind="master" if "master" not in selected["done"] else "preview"
                fr=selected["fr"];k=fr[kind];off=receiver.offset(k)
                first_request.setdefault(k,time.monotonic())
                if kind=='master':master_requests.append(time.monotonic())
                chunk=bridge.fetch(k,off)
                result=receiver.accept(k,off,chunk)
                if result=="complete":
                    marks[k]=time.monotonic();selected["done"].add(kind);complete+=1
                    if len(selected["done"])==2:active.remove(selected)
                peak=max(peak,rss_kib())
            th.join()
            end=time.monotonic();requests=bridge.requests
        proof=receiver.verify_all(); assert len(proof)==2*n
        for fr in frames:
            assert fr["preview"] in receiver.visible(fr["session"],fr["generation"])
        preview=[(marks[f["preview"]]-captured[f["frame"]])*1000 for f in frames]
        master=[(marks[f["master"]]-captured[f["frame"]])*1000 for f in frames]
        records=[{"id":f["frame"],"session":f["session"],"generation":f["generation"],"capture_ms":round((captured[f["frame"]]-start)*1000,3),"preview_ms":round(preview[i],3),"master_ms":round(master[i],3),"admission_ms":round((admission[f["frame"]]-captured[f["frame"]])*1000,3),"preview_first_request_ms":round((first_request[f["preview"]]-captured[f["frame"]])*1000,3),"master_first_request_ms":round((first_request[f["master"]]-captured[f["frame"]])*1000,3),"preview_transfer_span_ms":round((marks[f["preview"]]-first_request[f["preview"]])*1000,3),"master_transfer_span_ms":round((marks[f["master"]]-first_request[f["master"]])*1000,3),"source_preview_sha256":meta[f["preview"]]["sha256"],"source_master_sha256":meta[f["master"]]["sha256"]} for i,f in enumerate(frames)]
        last=max(captured.values())
        return {"n":n,"mode":mode,"rep":rep,"rate_Bps":rate,"cadence_ms":cadence*1000,"limit_frames":limit,"master_limit_frames":master_limit,"preview_queue_peak_frames":preview_qmax,"master_queue_peak_frames":master_qmax,"master_request_max_gap_ms":max([(b-a)*1000 for a,b in zip(master_requests,master_requests[1:])] or [0]),"master_first_request_p95_ms":percentile([(first_request[f["master"]]-captured[f["frame"]])*1000 for f in frames],.95),"wall_s":end-start,"proof_readback_s":time.monotonic()-end,"preview_p50_ms":percentile(preview,.5),"preview_p95_ms":percentile(preview,.95),"master_p50_ms":percentile(master,.5),"master_p95_ms":percentile(master,.95),"last_to_all_previews_ms":(max(marks[f["preview"]] for f in frames)-last)*1000,"last_to_all_objects_ms":(max(marks.values())-last)*1000,"peak_rss_kib":peak,"queue_peak_frames":qmax,"admission_p95_ms":percentile([(admission[f["frame"]]-captured[f["frame"]])*1000 for f in frames],.95),"producer_blocked":blocked,"requests":requests,"completed":len(proof),"lost":2*n-len(proof),"duplicate":0,"wrong_session":0,"source_bytes":sum(o["bytes"] for o in meta.values()),"preview_bytes":sum(meta[f["preview"]]["bytes"] for f in frames),"proof_sha256":sha(json.dumps(proof,sort_keys=True).encode()),"records":records}
    finally:receiver.close()

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);ap.add_argument("--counts",default="20,100")
    a=ap.parse_args();counts=list(map(int,a.counts.split(",")));a.out.mkdir(parents=True,exist_ok=True)
    rows=[]
    with tempfile.TemporaryDirectory(dir=a.out) as td:
        root=Path(td); src=root/'src';src.mkdir();frames,meta=generate(src,max(counts))
        manifest=[{k:v for k,v in o.items() if k!="path"} for o in meta.values()]
        (a.out/"source-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
        for n in counts:
            r=run_arm_separate(root/f"separate-{n}",frames[:n],meta,"priority",4*1024*1024,.2,0,8,128)
            r["mode"]="separate-credit-priority";rows.append(r)
            out={"environment":{"python":platform.python_version(),"pillow":PIL_VERSION,"platform":platform.platform(),"cpu_affinity":sorted(os.sched_getaffinity(0)),"nice":os.nice(0),"loadavg":os.getloadavg(),"peak_process_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},"scope":"separate admission credits, single paced link; synthetic no-person, not camera","rows":rows}
            (a.out/"results.json").write_text(json.dumps(out,indent=2)+"\n")
            print(n,round(r["preview_p95_ms"],2),round(r["last_to_all_previews_ms"],2),round(r["wall_s"],3),flush=True)
            import shutil;shutil.rmtree(root/f"separate-{n}")
if __name__=="__main__":main()

