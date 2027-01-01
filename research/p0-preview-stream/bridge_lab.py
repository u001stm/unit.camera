#!/usr/bin/env python3
"""Bounded, synthetic local loopback transport benchmark; not camera or tablet."""
import argparse, collections, csv, hashlib, hmac, http.client, io, json, math, os, platform, queue, random, re, resource, secrets, sqlite3, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PIL import Image, ImageDraw, __version__ as PIL_VERSION

CHUNK=65536
KEY_RE=re.compile(r"^[A-Z0-9_-]{1,40}$")
KINDS=("master","preview")
def sha(b): return hashlib.sha256(b).hexdigest()
def decode(data):
    with Image.open(io.BytesIO(data)) as im:
        if im.format!="JPEG": raise ValueError("not JPEG")
        im.load()
        rgb=im.convert("RGB")
        return list(rgb.size),sha(rgb.tobytes())
def fsync_dir(p):
    fd=os.open(p,os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)
def durable_write(p,data):
    with open(p,"wb") as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    fsync_dir(p.parent)
def key(session,generation,frame,kind):
    if not all(KEY_RE.fullmatch(v) for v in (session,generation,frame)) or kind not in KINDS:
        raise ValueError("bad key")
    return "/".join((session,generation,frame,kind))
def generate(root,n):
    """Independent unique synthetic color patterns, no persons or private inputs."""
    meta={}; frames=[]
    for i in range(n):
        session=f"S{i//20:03}"; generation=f"G{i//20:03}"; frame=f"F{i:04}"
        rgb=Image.frombytes("RGB",(1280,853),random.Random(500+i).randbytes(1280*853*3))
        d=ImageDraw.Draw(rgb); d.rectangle((16,16,200,95),fill=(20,25,30)); d.text((25,30),frame,fill="white")
        prev=rgb.copy(); prev.thumbnail((512,512),Image.Resampling.LANCZOS)
        objs=[]
        for kind,img,q in (("master",rgb,92),("preview",prev,85)):
            b=io.BytesIO(); img.save(b,"JPEG",quality=q,subsampling=0)
            data=b.getvalue(); k=key(session,generation,frame,kind)
            p=root/(sha(k.encode())+".jpg"); p.write_bytes(data)
            dim,pixel=decode(data)
            o={"key":k,"path":str(p),"bytes":len(data),"sha256":sha(data),"size":dim,"pixel_sha256":pixel}
            meta[k]=o; objs.append(k)
        frames.append({"session":session,"generation":generation,"frame":frame,"master":objs[0],"preview":objs[1]})
    assert len({o["sha256"] for o in meta.values()})==2*n
    return frames,meta

def mac(token,path): return hmac.new(token,path.encode(),hashlib.sha256).hexdigest()
class Bridge:
    def __init__(self,meta,rate):
        self.meta=meta;self.rate=rate;self.token=secrets.token_bytes(32); self.requests=0
        bridge=self
        class Handler(BaseHTTPRequestHandler):
            protocol_version="HTTP/1.0"
            def log_message(self,*_): pass
            def do_GET(self):
                if not hmac.compare_digest(self.headers.get("X-Lab-MAC",""),mac(bridge.token,self.path)):
                    self.send_error(403);return
                parts=self.path.split("/")
                if len(parts)!=7 or parts[1]!="chunk":
                    self.send_error(404);return
                try:
                    k=key(*parts[2:6]); off=int(parts[6])
                    o=bridge.meta[k]
                    if off<0 or off%CHUNK or off>=o["bytes"]:raise ValueError()
                except (KeyError,ValueError):
                    self.send_error(404);return
                with open(o["path"],"rb") as f:
                    f.seek(off); data=f.read(CHUNK)
                # Controlled, common aggregate single-link ceiling. Not a NIC or radio test.
                time.sleep(len(data)/bridge.rate)
                bridge.requests+=1
                self.send_response(200);self.send_header("Content-Type","application/octet-stream");self.send_header("Content-Length",str(len(data)))
                self.end_headers();self.wfile.write(data)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
    def __enter__(self):
        self.thread.start();return self
    def __exit__(self,*_):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def fetch(self,k,off,token=None):
        path="/chunk/"+k+"/"+str(off)
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_address[1],timeout=5)
        try:
            c.request("GET",path,headers={"X-Lab-MAC":mac(token or self.token,path)})
            r=c.getresponse()
            if r.status!=200: raise ValueError("HTTP "+str(r.status))
            data=r.read(CHUNK+1)
            if len(data)>CHUNK: raise ValueError("oversize")
            return data
        finally: c.close()

class Receiver:
    """Single writer; immutable explicit binding; durable complete ledger. Partial state is not visible."""
    def __init__(self,root,meta):
        self.root=root;self.root.mkdir(exist_ok=True,parents=True)
        self.db=sqlite3.connect(root/"ledger.sqlite")
        self.db.execute("PRAGMA journal_mode=WAL");self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS expected(k TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS complete(k TEXT PRIMARY KEY, digest TEXT NOT NULL,pixel TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS rejected(k TEXT, reason TEXT)")
        self.meta=meta
        for k,o in meta.items():
            payload=json.dumps({a:v for a,v in o.items() if a!="path"},sort_keys=True)
            self.db.execute("INSERT OR IGNORE INTO expected VALUES(?,?)",(k,payload))
            if self.db.execute("SELECT payload FROM expected WHERE k=?",(k,)).fetchone()[0]!=payload: raise ValueError("binding mismatch")
        self.db.commit()
    def close(self): self.db.close()
    def paths(self,k):
        digest=sha(k.encode())
        return self.root/(digest+".part"),self.root/(digest+".jpg")
    def verify(self,k,p):
        o=self.meta[k]
        b=p.read_bytes()
        if len(b)!=o["bytes"] or sha(b)!=o["sha256"]: raise ValueError("sha or size")
        dim,pixel=decode(b)
        if dim!=o["size"] or pixel!=o["pixel_sha256"]:raise ValueError("decoded mismatch")
        return pixel
    def recovered(self,k):
        """Recover rename-before-ledger-commit, but never trust an existing final blindly."""
        part,final=self.paths(k)
        if not final.exists(): return False
        pixel=self.verify(k,final)
        self.db.execute("INSERT OR IGNORE INTO complete VALUES(?,?,?)",(k,self.meta[k]["sha256"],pixel))
        if self.db.execute("SELECT digest,pixel FROM complete WHERE k=?",(k,)).fetchone()!=(self.meta[k]["sha256"],pixel):raise ValueError("receipt mismatch")
        self.db.commit();return True
    def offset(self,k):
        if k not in self.meta: raise ValueError("unbound")
        part,final=self.paths(k)
        if final.exists(): return self.meta[k]["bytes"]
        return part.stat().st_size if part.exists() else 0
    def accept(self,k,offset,data):
        if k not in self.meta: raise ValueError("unbound")
        o=self.meta[k];part,final=self.paths(k)
        if offset<0 or offset%CHUNK or offset>=o["bytes"] or len(data)!=min(CHUNK,o["bytes"]-offset): raise ValueError("bad range")
        if final.exists() and self.recovered(k):
            with open(final,"rb") as f:
                f.seek(offset)
                if f.read(len(data))!=data: raise ValueError("conflicting duplicate")
            return "duplicate"
        current=self.offset(k)
        if offset<current:
            with open(part,"rb") as f:
                f.seek(offset)
                if f.read(len(data))!=data:raise ValueError("conflicting duplicate")
            return "duplicate"
        if offset!=current:raise ValueError("out of order")
        with open(part,"ab") as f:
            f.write(data);f.flush()
            if offset+len(data)==o["bytes"]:os.fsync(f.fileno())
        if offset+len(data)<o["bytes"]:return "partial"
        try:pixel=self.verify(k,part)
        except (OSError,ValueError):
            rejected=part.with_suffix(".rejected")
            if rejected.exists(): raise ValueError("prior mismatch hold")
            os.rename(part,rejected);fsync_dir(self.root)
            self.db.execute("INSERT INTO rejected VALUES(?,?)",(k,"sha/decode"));self.db.commit()
            raise ValueError("integrity HOLD")
        if final.exists():raise ValueError("write collision")
        os.rename(part,final);fsync_dir(self.root)
        self.db.execute("INSERT INTO complete VALUES(?,?,?)",(k,o["sha256"],pixel));self.db.commit()
        return "complete"
    def visible(self,session,generation):
        prefix=key(session,generation,"DUMMY","preview").rsplit("/",2)[0]+"/"
        return [k for (k,) in self.db.execute("SELECT k FROM complete ORDER BY k") if k.startswith(prefix) and k.endswith("/preview")]
    def verify_all(self):
        actual={}
        for k,d,pixel in self.db.execute("SELECT * FROM complete ORDER BY k"):
            observed=self.verify(k,self.paths(k)[1])
            assert d==self.meta[k]["sha256"] and pixel==observed
            actual[k]={"sha256":d,"pixel_sha256":pixel}
        return actual

def percentile(a,q):
    return sorted(a)[max(0,math.ceil(len(a)*q)-1)]
def rss_kib():
    with open("/proc/self/status") as f:
        return int(next(l.split()[1] for l in f if l.startswith("VmRSS:")))
def run_arm(root,frames,allmeta,mode,rate,cadence,rep,limit):
    n=len(frames); meta={k:allmeta[k] for fr in frames for k in (fr["master"],fr["preview"])}
    active=[]; todo=queue.Queue(maxsize=limit); captured={}; admission={}; marks={}; admitted=0
    peak=rss_kib(); qmax=0; blocked=0; start=time.monotonic()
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
                while len(active)<limit:
                    try:fr=todo.get_nowait()
                    except queue.Empty:break
                    active.append({"fr":fr,"done":set()})
                    admission[fr["frame"]]=time.monotonic();admitted+=1
                if not active:
                    time.sleep(.001);continue
                qmax=max(qmax,len(active)+todo.qsize())
                if mode=="priority":
                    selected=next((a for a in active if "preview" not in a["done"]),active[0])
                    kind="preview" if "preview" not in selected["done"] else "master"
                else:
                    selected=active[0];kind="master" if "master" not in selected["done"] else "preview"
                fr=selected["fr"];k=fr[kind];off=receiver.offset(k)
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
        records=[{"id":f["frame"],"session":f["session"],"generation":f["generation"],"capture_ms":round((captured[f["frame"]]-start)*1000,3),"preview_ms":round(preview[i],3),"master_ms":round(master[i],3),"admission_ms":round((admission[f["frame"]]-captured[f["frame"]])*1000,3),"source_preview_sha256":meta[f["preview"]]["sha256"],"source_master_sha256":meta[f["master"]]["sha256"]} for i,f in enumerate(frames)]
        last=max(captured.values())
        return {"n":n,"mode":mode,"rep":rep,"rate_Bps":rate,"cadence_ms":cadence*1000,"limit_frames":limit,"wall_s":end-start,"proof_readback_s":time.monotonic()-end,"preview_p50_ms":percentile(preview,.5),"preview_p95_ms":percentile(preview,.95),"master_p50_ms":percentile(master,.5),"master_p95_ms":percentile(master,.95),"last_to_all_previews_ms":(max(marks[f["preview"]] for f in frames)-last)*1000,"last_to_all_objects_ms":(max(marks.values())-last)*1000,"peak_rss_kib":peak,"queue_peak_frames":qmax,"admission_p95_ms":percentile([(admission[f["frame"]]-captured[f["frame"]])*1000 for f in frames],.95),"producer_blocked":blocked,"requests":requests,"completed":len(proof),"lost":2*n-len(proof),"duplicate":0,"wrong_session":0,"source_bytes":sum(o["bytes"] for o in meta.values()),"preview_bytes":sum(meta[f["preview"]]["bytes"] for f in frames),"proof_sha256":sha(json.dumps(proof,sort_keys=True).encode()),"records":records}
    finally:receiver.close()

class Faults(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.src=self.root/"src";self.src.mkdir();self.frames,self.meta=generate(self.src,2)
        # Explicitly distinct second pupil/generation for isolation tests.
        for kind in KINDS:
            old=self.frames[1][kind];new=key("S001","G001","F0001",kind)
            o=self.meta.pop(old);o["key"]=new;self.meta[new]=o;self.frames[1][kind]=new
        self.recv=Receiver(self.root/"recv",self.meta);self.k=self.frames[0]["master"]
    def tearDown(self):self.recv.close();self.tmp.cleanup()
    def data(self,k):return Path(self.meta[k]["path"]).read_bytes()
    def deliver(self,k,start=0):
        data=self.data(k)
        for off in range(start,len(data),CHUNK): self.recv.accept(k,off,data[off:off+CHUNK])
    def test_bad_mac_and_unbound(self):
        with Bridge(self.meta,100*1024*1024) as b:
            with self.assertRaisesRegex(ValueError,"403"):b.fetch(self.k,0,b"x"*32)
            with self.assertRaisesRegex(ValueError,"404"):b.fetch(key("S777","G777","F0000","master"),0)
    def test_duplicate_and_conflict(self):
        data=self.data(self.k);self.assertEqual(self.recv.accept(self.k,0,data[:CHUNK]),"partial")
        self.assertEqual(self.recv.accept(self.k,0,data[:CHUNK]),"duplicate")
        with self.assertRaisesRegex(ValueError,"conflicting"):self.recv.accept(self.k,0,b"z"*CHUNK)
        self.deliver(self.k,CHUNK);self.assertEqual(self.recv.accept(self.k,0,data[:CHUNK]),"duplicate")
        self.assertEqual(len(self.recv.verify_all()),1)
    def test_disconnect_restart_partial(self):
        data=self.data(self.k);self.recv.accept(self.k,0,data[:CHUNK])
        self.recv.close();self.recv=Receiver(self.root/"recv",self.meta)
        self.assertEqual(self.recv.offset(self.k),CHUNK)
        self.deliver(self.k,CHUNK);self.assertEqual(len(self.recv.verify_all()),1)
    def test_rename_before_receipt_recovery(self):
        p,final=self.recv.paths(self.k);durable_write(p,self.data(self.k));os.rename(p,final);fsync_dir(final.parent)
        self.recv.close();self.recv=Receiver(self.root/"recv",self.meta)
        self.assertTrue(self.recv.recovered(self.k));self.assertEqual(len(self.recv.verify_all()),1)
    def test_late_prior_and_wrong_generation(self):
        a=self.frames[0]["preview"];b=self.frames[1]["preview"]
        self.deliver(b)
        self.deliver(a)
        self.assertEqual(self.recv.visible("S001","G001"),[b])
        self.assertEqual(self.recv.visible("S000","G000"),[a])
        with self.assertRaisesRegex(ValueError,"unbound"):self.recv.accept(key("S000","G001","F0000","preview"),0,self.data(a)[:CHUNK])
    def test_truncation_out_of_order(self):
        data=self.data(self.k)
        with self.assertRaisesRegex(ValueError,"bad range"):self.recv.accept(self.k,0,data[:CHUNK-1])
        with self.assertRaisesRegex(ValueError,"out of order"):self.recv.accept(self.k,CHUNK,data[CHUNK:2*CHUNK])
        self.assertEqual(self.recv.verify_all(),{})
    def test_corrupt_hold(self):
        data=bytearray(self.data(self.k));data[23]^=1
        with self.assertRaisesRegex(ValueError,"integrity HOLD"):
            for off in range(0,len(data),CHUNK):self.recv.accept(self.k,off,bytes(data[off:off+CHUNK]))
        self.assertEqual(self.recv.verify_all(),{}); self.assertTrue(self.recv.paths(self.k)[0].with_suffix(".rejected").exists())
    def test_binding_reuse_rejected(self):
        conflicting={**self.meta,self.k:{**self.meta[self.k],"sha256":"0"*64}}
        with self.assertRaisesRegex(ValueError,"binding mismatch"):Receiver(self.root/"recv",conflicting)

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path);ap.add_argument("--test",action="store_true");ap.add_argument("--reps",type=int,default=2);ap.add_argument("--counts",default="1,10,20,100");a=ap.parse_args()
    if a.test:
        unittest.main(argv=["bridge_lab"],verbosity=2);return
    if not a.out:ap.error("--out required")
    a.out.mkdir(exist_ok=True,parents=True);counts=list(map(int,a.counts.split(","))); rows=[]
    with tempfile.TemporaryDirectory(dir=a.out) as td:
        root=Path(td);src=root/"src";src.mkdir()
        frames,meta=generate(src,max(counts))
        source_manifest=[{k:v for k,v in o.items() if k!="path"} for o in meta.values()]
        (a.out/"source-manifest.json").write_text(json.dumps(source_manifest,indent=2)+"\n")
        for n in counts:
            for rep in range(a.reps):
                for mode in (("fifo","priority") if rep%2==0 else ("priority","fifo")):
                    # Separate scratch for each arm; exact same fixture digests and cadence.
                    arm=root/("r"+str(rep)+"-"+str(n)+"-"+mode)
                    r=run_arm(arm,frames[:n],meta,mode,4*1024*1024,.2,rep,32);rows.append(r)
                    (a.out/"results.json").write_text(json.dumps({"environment":{"python":platform.python_version(),"pillow":PIL_VERSION,"platform":platform.platform(),"cpu_affinity":sorted(os.sched_getaffinity(0)),"nice":os.nice(0),"loadavg":os.getloadavg(),"peak_process_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},"scope":"synthetic no-person, loopback paced link, actual disk and JPEG decode/readback; not camera/tablet/physical radio","rows":rows},indent=2)+"\n")
                    print(n,rep,mode,round(r["preview_p95_ms"],2),round(r["last_to_all_previews_ms"],2),round(r["wall_s"],3),flush=True)
                    # Delete only this newly generated disposable arm after its receipt.
                    import shutil;shutil.rmtree(arm)
        # A deliberately separate low-congestion 20-shot discriminator, same exact fixtures.
        if max(counts)>=20:
            for mode in ("fifo","priority"):
                arm=root/("uncongested-"+mode);r=run_arm(arm,frames[:20],meta,mode,16*1024*1024,.2,0,32);rows.append(r)
                print("uncongested",mode,round(r["preview_p95_ms"],2),flush=True)
        for group in set((r["n"],r["rate_Bps"]) for r in rows):
            same=[r for r in rows if (r["n"],r["rate_Bps"])==group]
            assert len({r["proof_sha256"] for r in same})==1
        out={"environment":{"python":platform.python_version(),"pillow":PIL_VERSION,"platform":platform.platform(),"cpu_affinity":sorted(os.sched_getaffinity(0)),"nice":os.nice(0),"loadavg":os.getloadavg(),"peak_process_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},"scope":"synthetic no-person, loopback paced link, actual disk and JPEG decode/readback; not camera/tablet/physical radio","rows":rows}
        (a.out/"results.json").write_text(json.dumps(out,indent=2)+"\n")
        with open(a.out/"benchmarks.csv","w",newline="") as f:
            field=[k for k in rows[0] if k!="records"];w=csv.DictWriter(f,fieldnames=field);w.writeheader();w.writerows({k:v for k,v in r.items() if k!="records"} for r in rows)
if __name__=="__main__":main()

