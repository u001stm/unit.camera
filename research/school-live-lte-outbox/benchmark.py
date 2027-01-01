"""Actual paced localhost HTTP PUT + independent GET + WAL/FULL queue. Synthetic JPEG only."""
import argparse,csv,json,math,platform,resource,sqlite3,statistics,tempfile,time,threading
from pathlib import Path
from PIL import __version__ as pillow_version,features
from outbox import *
from fixtures import fixture
from mock_provider import LocalProvider

def percentiles(values):
    v=sorted(values)
    return {f"p{p}":round(v[max(0,math.ceil(len(v)*p/100)-1)],3) for p in (50,95)} if v else {}

def cohort():
    c=[fixture(i) for i in range(100)]
    assert len({m["output_sha256"] for m,b in c})==100
    return c

def arm(c,n,rate,repeat):
    with tempfile.TemporaryDirectory(prefix="camera-lte-arm-") as d:
        path=Path(d);q=Outbox(path/'local.db',clock=time.monotonic);pr=LocalProvider(path/'mock.db')
        try:
            p=LoopbackProvider(pr.port,pr.token,rate);w=Worker(q,p)
            v=c[:n]; enqueue=[]; start=time.monotonic()
            for m,b in v:
                t=time.monotonic();q.enqueue(m,b);enqueue.append((time.monotonic()-t)*1000)
            enqueued=time.monotonic()
            while w.step():pass
            end=time.monotonic()
            rows=q.status();truth=pr.truth()
            expected={m["destination"]:(len(b),sha(b)) for m,b in v}
            assert len(rows)==n and len(truth)==n
            assert all(r["state"]=="VERIFIED" and r["attempt"]==1 for r in rows)
            assert all((r["size"],r["sha256"])==expected[k] and r["stored_sha256"]==r["sha256"] for k,r in truth.items())
            assert set(truth)==set(expected)
            assert all(json.loads(r["receipt"])["source_session_id"]==next(m["session_id"] for m,b in v if m["destination"]==r["dest"]) for r in rows)
            logical=sum(len(b) for m,b in v)
            assert p.sent==logical and p.received==logical
            assert sum(i["bytes_received"] for i in pr.calls)==logical
            assert sum(i["committed"] for i in pr.calls)==n
            assert all(m["output_sha256"]==sha(b) for m,b in v)
            return dict(n=n,rate_target_mbit=rate,repeat=repeat,distinct_output_sha=n,logical_bytes=logical,
                        sent_bytes=p.sent,readback_bytes=p.received,remote_received_bytes=sum(i["bytes_received"] for i in pr.calls),
                        puts=sum(i["method"]=="PUT" for i in pr.calls),gets=sum(i["method"]=="GET" for i in pr.calls),
                        verified=n,holds=0,wrong_session=0,duplicate_commits=0,source_fixture_unchanged=n,
                        expected_remote_root_sha=sha(canon(expected).encode()),
                        actual_remote_root_sha=sha(canon({k:(v["size"],v["sha256"]) for k,v in truth.items()}).encode()),
                        queue_peak=n,ready_to_verified_ms=percentiles([(r["verified"]-r["ready"])*1000 for r in rows]),
                        enqueue_ms=percentiles(enqueue),full_wall_s=round(end-start,6),enqueue_wall_s=round(enqueued-start,6),
                        drain_wall_s=round(end-enqueued,6),effective_upload_mbit=round(logical*8/(end-enqueued)/1e6,4),
                        wire_floor_upload_s=round(logical*8/(rate*1e6),6),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        finally:q.close();pr.close()

def fault_matrix(c):
    m,b=c[0];d=m["destination"];output=[]
    for name,action in (("lost_ack","drop_after_commit"),("partial","drop_partial"),("existing_exact","existing"),("429_then_503","backoff")):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);now=[1000000.0];q=Outbox(path/'local.db',clock=lambda:now[0]);pr=LocalProvider(path/'mock.db')
            try:
                if action=="existing":pr.seed(d,b)
                elif action=="backoff":pr.add("GET",d,429,503)
                else:pr.add("PUT",d,action)
                p=LoopbackProvider(pr.port,pr.token,20);w=Worker(q,p)
                start=time.monotonic();q.enqueue(m,b);states=[];delays=[]
                for i in range(6):
                    assert w.step()
                    row=q.status()[0];states.append([row["state"],row["reason"]])
                    if row["state"]=="VERIFIED":break
                    delay=row["due"]-now[0];delays.append(delay);now[0]+=delay+.001
                assert states[-1][0]=="VERIFIED"
                assert pr.truth()[d]["sha256"]==sha(b)
                output.append(dict(name=name,states=states,virtual_retry_delays_s=delays,actual_wall_s=round(time.monotonic()-start,6),
                                   fixture_bytes=len(b),client_sent=p.sent,remote_received=sum(x["bytes_received"] for x in pr.calls),
                                   readback_bytes=p.received,put_calls=sum(x["method"]=="PUT" for x in pr.calls),
                                   provider_commits=sum(x["committed"] for x in pr.calls),truth_sha=pr.truth()[d]["sha256"],
                                   no_reencode=True))
            finally:q.close();pr.close()
    return output

def isolate(c):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d);pr=LocalProvider(path/'remote.db');q=Outbox(path/'local.db',clock=time.monotonic)
        m,b=c[0];q.enqueue(m,b);q.close();ready=threading.Event();done=threading.Event();error=[]
        def run():
            db=Outbox(path/'local.db',clock=time.monotonic)
            provider=LoopbackProvider(pr.port,pr.token,0.1)
            class Signal:
                sent=0
                def call(self,method,dest,data=None):
                    if method=="PUT":ready.set()
                    x=provider.call(method,dest,data);self.sent=provider.sent;return x
            try:Worker(db,Signal()).step()
            except Exception as e:error.append(repr(e))
            finally:db.close();done.set()
        t=threading.Thread(target=run);t.start();assert ready.wait(5)
        db=connect_db(path/'local.db')
        db.execute("CREATE TABLE preview_selection_standin(i INTEGER PRIMARY KEY)")
        values=[]
        for i in range(30):
            start=time.monotonic();db.execute("INSERT INTO preview_selection_standin VALUES(?)",(i,))
            values.append((time.monotonic()-start)*1000);time.sleep(.01)
            assert not done.is_set()
        count=db.execute("SELECT count(*) FROM preview_selection_standin").fetchone()[0];db.close()
        t.join(8);assert done.is_set() and not error and count==30
        pr.close()
        return dict(action_count=count,paced_mbit=0.1,standin_only=True,sql_commit_latency_ms=percentiles(values),
                    all_actions_completed_during_pending_transfer=True,errors=error)

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--output",type=Path,default=Path("results.json"));args=ap.parse_args()
    c=cohort();rows=[]
    # Each n uses identical prefix at every rate. Fresh DB per arm. Second/third 20-frame pair
    # checks repeat variance without pretending independent corpus.
    for rate in (20,10,5,1):
        for n in (1,10,20,100,20,20):
            rep=sum(x["rate_target_mbit"]==rate and x["n"]==n for x in rows)
            row=arm(c,n,rate,rep);rows.append(row)
            print(f"rate={rate} n={n} rep={rep} wall={row['full_wall_s']:.3f}s p95={row['ready_to_verified_ms']['p95']:.2f}ms",flush=True)
    faults=fault_matrix(c);isolation=isolate(c)
    result=dict(status="PASS bounded localhost mock only",production="HOLD",actual_yandex=False,actual_lte=False,
                actual_human_time_min=None,fixture_geometry=[160,112],jpeg_quality=100,sampling="4:4:4",icc="fixed sRGB",
                unique_corpus=100,source_hashes=[m["source_sha256"] for m,b in c],output_hashes=[m["output_sha256"] for m,b in c],
                bytes_per_fixture=[len(b) for m,b in c],hardware={"platform":platform.platform(),"machine":platform.machine(),
                  "cpu_affinity":sorted(__import__("os").sched_getaffinity(0)),"python":platform.python_version(),
                  "sqlite":sqlite3.sqlite_version,"pillow":pillow_version,"libjpeg_turbo":features.version("libjpeg_turbo"),
                  "lcms":features.version("littlecms2"),"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  "gpu":None,"nic":'loopback 127.0.0.1',"storage":'temporary local scratch; physical durability unmeasured'},
                terms={"clock":"monotonic actual", "timing_scope":"all ready rapidly persisted, serial upload and full GET verification, end at final receipt",
                       "rate":"actual paced 4096-byte sends, no network emulation beyond payload pacing; verification GET unpaced",
                       "repeats":"same prefix corpus, fresh DB, 20 repeated 3 per rate; shared host CPU affinity one/nice19"},
                rows=rows,failures=faults,local_selection_standin=isolation)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    csvpath=args.output.with_suffix(".csv")
    with csvpath.open("w") as f:
        writer=csv.DictWriter(f,fieldnames=["n","rate_target_mbit","repeat","logical_bytes","verified","full_wall_s","drain_wall_s",
          "effective_upload_mbit","ready_p50_ms","ready_p95_ms","enqueue_p50_ms","enqueue_p95_ms","sent_bytes","readback_bytes",
          "wrong_session","duplicate_commits","holds","peak_rss_kib"])
        writer.writeheader()
        for r in rows:
            o={k:r[k] for k in writer.fieldnames if k in r}
            o.update(ready_p50_ms=r["ready_to_verified_ms"]["p50"],ready_p95_ms=r["ready_to_verified_ms"]["p95"],
                     enqueue_p50_ms=r["enqueue_ms"]["p50"],enqueue_p95_ms=r["enqueue_ms"]["p95"])
            writer.writerow(o)
if __name__=="__main__":main()
