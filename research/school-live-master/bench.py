"""Small actual master adapter benchmark; generated Bayer fixtures and optional exact public stock inputs."""
import argparse, csv, json, os, platform, resource, shutil, sys, tempfile, time
from pathlib import Path
import numpy as np
from master import *
from test_master import fixture_manifest,UPSTREAM

def percent(vals):
    return {"p50_s":float(np.percentile(vals,50)),"p95_s":float(np.percentile(vals,95))}
def compare(src,m,eng,out,order):
    jobs=validate(m); results={}; parity=None; start=mono()
    for arm in order:
        t=mono()
        if arm=="direct":
            values=[]
            for j in jobs:
                o=j["original"]; start_item=mono()
                read_stable(src,o["leaf"],MAX_BYTES,o["source_sha"],o["source_bytes"])
                data,p,render=eng.render(src/o["leaf"],j["recipe"])
                read_stable(src,o["leaf"],MAX_BYTES,o["source_sha"],o["source_bytes"])
                values.append({"key":j["key"],**p,"wall_s":mono()-start_item})
            results["direct"]={"wall_s":mono()-t,"per_frame":percent([v["wall_s"] for v in values]),"rows":values}
        else:
            r=Queue(src,out).run(m,eng,workers=1)
            need(all(x["state"]=="READY" and x["attempts"]==1 for x in r["rows"]),"BENCH_HOLD")
            p=[x["proof"] for x in r["rows"]]
            results["queued"]={"wall_s":mono()-t,"queue_wall_s":r["wall_s"],"per_frame_worker":percent([v["worker_s"] for v in p]),"per_frame_verify_publish":percent([v["verify_publish_s"] for v in p]),"rows":p}
    a={r["key"]:r for r in results["direct"]["rows"]}; b={r["job_key"]:r for r in results["queued"]["rows"]}
    fields=("output_sha","pixel_sha","icc_sha","exif_sha","geometry","bytes","capture_exif")
    parity=sum(all(a[k][f]==b[k][f] for f in fields) for k in a)
    need(parity==len(jobs),"BENCH_PARITY")
    r=Queue(src,out).run(m,eng,workers=1)
    need(all(x["action"]=="RECONCILED" for x in r["actions"]),"RESUME")
    unchanged=sum(read_stable(src,j["original"]["leaf"],MAX_BYTES,j["original"]["source_sha"],j["original"]["source_bytes"])[0]==j["original"]["source_sha"] for j in jobs)
    return {"n":len(jobs),"order":order,"parity":parity,"exact_fields":list(fields),"source_distinct":len({j["original"]["source_sha"] for j in jobs}),"unchanged":unchanged,"direct":results["direct"],"queued":results["queued"],"resume_s":r["wall_s"],"resume_rerenders":0,"peak_rss_KiB_process_to_date":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"wall_including_both_and_resume_s":mono()-start}

PUBLIC=[
 {"name":"Canon EOS 20D","sha":"db78660d48589130d99e0bc621424851eb0f84df052634fb5bc89c7a02fe7033","bytes":7489116,"ext":".cr2","license":"CC0 1.0","url":"https://rawdb.dnglab.org/api/download/Canon/EOS%2020D/raw_modes/Canon%20EOS%2020D_ISO_800.CR2"},
 {"name":"Sony ILCE-7RM2","sha":"a606ebf1dcc6704f03f2966326c60a87dd6bdb3704464b3897c10349a10d3a19","bytes":43286528,"ext":".arw","license":"CC0 1.0","url":"https://rawdb.dnglab.org/api/download/Sony/ILCE-7RM2/raw_modes/ILCE-7RM2_ISO_100_12bits_Compressed%20RAW.ARW"}
]
def public_probes(root,eng,args):
    import rawpy
    src,m=fixture_manifest(root/"fixture",3,scope="public-cc0-fixture")
    cases=[]
    for i,(f,provided) in enumerate(zip(PUBLIC,(args.public_canon,args.public_sony))):
        if provided is None:continue
        p=Path(provided);o=src/("public"+str(i)+f["ext"])
        need(p.stat().st_size==f["bytes"] and sha(p.read_bytes())==f["sha"],"PUBLIC_DIGEST")
        shutil.copyfile(p,o)
        with rawpy.imread(str(o)) as raw:
            g=raw.camera_whitebalance[1];w=list(raw.camera_whitebalance)
            if w[3]<=0:w[3]=g
            wb=[v/g for v in w];size=(raw.sizes.width,raw.sizes.height)
            if raw.sizes.flip in (5,6):size=size[::-1]
        note=None
        if max(size)<=5000:
            try:eng.engine.capture(o)
            except ValueError as e:note=str(e) if str(e).startswith("HOLD • ExifTool") else "METADATA_HOLD"
        cid="public-fixture-capture-"+str(i);oid="public-fixture-original-"+str(i);sid=m["sessions"][0]["source_session_id"]
        # This is a simulated explicit capture binding around public source bytes,
        # not a verified physical remote capture or actual companion JPEG.
        buf=io.BytesIO();Image.new("RGB",(32,24),(20+i,30+i,40+i)).save(buf,"JPEG");preview=buf.getvalue()
        e={"version":1,"capture_id":cid,"source_session_id":sid,"source_id":sha(preview),"sha256":sha(preview),"original_id":oid,"generation":"public-simulator","mime":"image/jpeg","bytes":len(preview),"transport":"simulated","arrival_ns":0,"issued_ns":0,"capture_time":None,"correction":None}
        orec={"capture_id":cid,"source_session_id":sid,"original_id":oid,"source_sha":f["sha"],"source_bytes":f["bytes"],"leaf":o.name,"binding":"EXPLICIT_VERIFIED_SOURCE_RECORD"}
        m["frames"].append({"event":e,"original":orec,"required":True,"category":"group","recipe":{"version":1,"mode":"BASELINE_ONLY","wb":wb,"ev":0,"reference":"public-camera-wb-unreviewed"}})
        cases.append({**f,"capture_id":cid,"native_geometry":list(size),"metadata_probe":note})
    if not cases:return []
    r=Queue(src,root/"out").run(m,eng)
    for c in cases:
        j=next(j for j in validate(m) if j["capture_id"]==c["capture_id"])
        row=next(x for x in r["rows"] if x["k"]==j["key"])
        c["state"]=row["state"];c["typed_reason"]=row["reason"];c["source_unchanged"]=sha((src/j["original"]["leaf"]).read_bytes())==c["sha"]
    return {"scope":"two previously downloaded CC0 RAW source preflight through real adapter; no public render promoted; fake binding for regression only","cases":cases,"all_queue_rows":[{"state":x["state"],"reason":x["reason"]} for x in r["rows"]],"wall_s":r["wall_s"]}

def main():
    p=argparse.ArgumentParser();p.add_argument("--result",required=True);p.add_argument("--public-canon");p.add_argument("--public-sony");a=p.parse_args()
    eng=Engine(UPSTREAM);rows=[]
    with tempfile.TemporaryDirectory(prefix="master-bench-") as tmp:
        root=Path(tmp)
        # 1 frame stage measurement only; valid final selection requires >=3.
        src,m=fixture_manifest(root/"one",3)
        j=validate(m)[0];t=mono();data,p1=render_job(src,root,eng,j);one=mono()-t
        b0,p0,t0=eng.render(src/j["original"]["leaf"],j["recipe"])
        need(sha(data)==sha(b0) and p1["pixel_sha"]==p0["pixel_sha"],"ONE_PARITY")
        one_result={"n":1,"scope":"single worker stage incl snapshot, render, inspect, independent decoded JPEG proof and source revalidation; NOT a completed pupil/gallery queue","wall_s":one,"direct_wall_s":t0,"source_sha":p1["source_sha"],"output_sha":p1["output_sha"],"bytes":p1["bytes"],"exact":True}
        for n in (3,10,20,100):
            src,m=fixture_manifest(root/str(n),n)
            for rep,order in enumerate((["direct","queued"],["queued","direct"])):
                rows.append(compare(src,m,eng,root/("out-"+str(n)+"-"+str(rep)),order))
        public=public_probes(root/"public",eng,a)
    cpu=next((s.split(":",1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines() if s.startswith("model name")),"unknown")
    result={"schema":"unit.school.master.bench/1","engine_commit":PIN,"engine_lock":eng.version,"engine_api":ENGINE_API,"libraw":list(__import__("rawpy").libraw_version),"scope":"actual pinned RC3 engine tiny synthetic DNG (192x128), 2 matched AB/BA runs per cohort, same prefix of generator; no actual school portrait quality or 5000px throughput claim","machine":{"platform":platform.platform(),"python":platform.python_version(),"cpu":cpu,"cgroup_cpu_max":Path("/sys/fs/cgroup/cpu.max").read_text().strip() if Path("/sys/fs/cgroup/cpu.max").is_file() else None,"omp":os.environ.get("OMP_NUM_THREADS"),"nice":os.getpriority(os.PRIO_PROCESS,0),"affinity_cpus":len(os.sched_getaffinity(0)),"gpu_tested":False},"one_frame":one_result,"runs":rows,"public_probes":public,"human_minutes":None,"retouch":"OFF_UNQUALIFIED","production":False,"uploads":0}
    path=Path(a.result);path.write_bytes(json.dumps(result,sort_keys=True,separators=(",",":")).encode()+b"\n")
    with path.with_suffix(".csv").open("w") as f:
        fields=["n","order","source_distinct","parity","unchanged","direct_wall_s","queued_wall_s","direct_p50_s","direct_p95_s","worker_p50_s","worker_p95_s","publish_p50_s","publish_p95_s","resume_s","resume_rerenders","peak_rss_KiB"]
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:
            w.writerow(dict(n=r["n"],order="/".join(r["order"]),source_distinct=r["source_distinct"],parity=r["parity"],unchanged=r["unchanged"],direct_wall_s=r["direct"]["wall_s"],queued_wall_s=r["queued"]["wall_s"],direct_p50_s=r["direct"]["per_frame"]["p50_s"],direct_p95_s=r["direct"]["per_frame"]["p95_s"],worker_p50_s=r["queued"]["per_frame_worker"]["p50_s"],worker_p95_s=r["queued"]["per_frame_worker"]["p95_s"],publish_p50_s=r["queued"]["per_frame_verify_publish"]["p50_s"],publish_p95_s=r["queued"]["per_frame_verify_publish"]["p95_s"],resume_s=r["resume_s"],resume_rerenders=r["resume_rerenders"],peak_rss_KiB=r["peak_rss_KiB_process_to_date"]))
    print(json.dumps({"rows":len(rows),"parity":sum(x["parity"] for x in rows),"one":one_result,"public":public},indent=2))
if __name__=="__main__":main()
