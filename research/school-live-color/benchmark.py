import csv,json,os,platform,resource,sys,time
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
import PIL,numpy as np
from PIL import features
from fixtures import *

def stats(values):
    return {"p50":float(np.percentile(values,50)),"p95":float(np.percentile(values,95)),"max":max(values)} if values else None

def benchmark():
    started=time.perf_counter_ns()
    ref=gen(999);cal_start=time.perf_counter_ns();cal=calibrate(ref,ctx(ref,999,ref=True));cal_ms=(time.perf_counter_ns()-started)/1e6;cal_only=(time.perf_counter_ns()-cal_start)/1e6
    rows=[];summaries=[]; all_hashes=set(); receipt_list=[]
    with TemporaryDirectory(prefix="unit-preview-color-") as d:
        p=Path(d)/"source.jpg"
        for n in (1,10,20,100):
            group=[]
            for i in range(n):
                seed=n*1000+i;ev=float(np.random.default_rng(seed).uniform(-.045,.045)); data=gen(seed,bright=ev)
                p.write_bytes(data);source=p.read_bytes();c=ctx(source,seed,cal=cal);t,event=ticket_event(source,c)
                before=time.perf_counter_ns();out,r=capture_preview(event,source,t,c,cal,expected_ticket_sha256=t["receipt_sha256"]);project_correction(event,r);ms=(time.perf_counter_ns()-before)/1e6
                assert sha(p.read_bytes())==sha(source)==r["source_sha256"] and out is not None and sha(out)==r["output_sha256"]
                assert sha(source) not in all_hashes;all_hashes.add(sha(source))
                row={"n":n,"i":i,"seed":seed,"actual_input_sha256":sha(source),"output_sha256":sha(out),"input_bytes":len(source),"output_bytes":len(out),"status":r["status"],"reason":";".join(r["reasons"]),"external_capture_wrapper_ms":ms,"adapter_ms":r.get("elapsed_cumulative_ms",{}).get("total"),"decode_ms":r.get("elapsed_cumulative_ms",{}).get("decode"),"validate_cumulative_ms":r.get("elapsed_cumulative_ms",{}).get("validate"),"transform_verify_cumulative_ms":r.get("elapsed_cumulative_ms",{}).get("transform_encode_verify"),"white_B":r["metrics"]["white_B"] if r["metrics"] else None,"white_spread_p95":r["metrics"]["white_spread_p95"] if r["metrics"] else None,"neutral_de00":r["metrics"]["neutral_de00"] if r["metrics"] else None,"witness_de00":r["metrics"]["witness_de00"] if r["metrics"] else None,"max_abs_ev":max(map(abs,r["metrics"]["residual_EV"].values())) if r["metrics"] else None,"white_clip":r["metrics"]["white_hi_clip"] if r["metrics"] else None,"file_readback_source_unchanged":True}
                group.append(row);rows.append(row);receipt_list.append(r)
            summaries.append({"n":n,"unique":len(group),"status":dict(Counter(r["status"] for r in group)),"external_capture_wrapper_ms":stats([r["external_capture_wrapper_ms"] for r in group]),"accepted_adapter_ms":stats([r["adapter_ms"] for r in group if r["white_B"] is not None]),"decode_ms":stats([r["decode_ms"] for r in group if r["decode_ms"] is not None]),"total_input_bytes":sum(r["input_bytes"] for r in group),"total_output_bytes":sum(r["output_bytes"] for r in group)})
    metadata={"scope":"actual synthetic non-person JPEG display-byte transform, no physical camera or tablet; no RAW","python":sys.version.split()[0],"pillow":PIL.__version__,"numpy":np.__version__,"libjpeg":features.version_codec("jpg"),"libjpeg_turbo":features.version_feature("libjpeg_turbo"),"platform":platform.platform(),"cpu_model":next((line.split(':',1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('model name')),None),"taskset_affinity":sorted(os.sched_getaffinity(0)),"nice":os.nice(0),"openblas_threads":os.environ.get("OPENBLAS_NUM_THREADS"),"omp_threads":os.environ.get("OMP_NUM_THREADS"),"pixel_geometry":list(SIZE),"quality":Q,"reference_wall_ms_including_fixture_gen":cal_ms,"calibrate_only_ms":cal_only,"process_peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"total_unique":len(all_hashes),"receipt_count":len(rows),"source_unchanged":all(r["file_readback_source_unchanged"] for r in rows),"summary":summaries,"quality_block_summary":block_summary(receipt_list),"reference_calibration":cal,"status":dict(Counter(r["status"] for r in rows)),"physical_device":"HOLD_NOT_AVAILABLE","human_minutes":None}
    Path("results.json").write_text(json.dumps(metadata,indent=2)+"\n")
    with Path("measurements.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(json.dumps({k:v for k,v in metadata.items() if k not in ("reference_calibration","taskset_affinity")},indent=2))
if __name__=="__main__":benchmark()

