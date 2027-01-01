"""Local research adapter: immutable session-linked RAW -> pinned UNIT engine -> private staged JPEG.
No delivery authorization. Retouch stays OFF. No personal images are accepted in this pilot.
"""
from __future__ import annotations
import argparse, contextlib, hashlib, importlib.metadata, io, json, math, os, re, sqlite3, stat, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, JpegImagePlugin

SCHEMA = "unit.school.master/1"
PIN = "26bf7d1ceb998a10b6316ae040dc29fe7687a238"
ICC_PIN = "883c969416a95e2a1ae8adb1afbc18c87c1f39ae976f6389720f996d96e597ce"
ENGINE_API = "0.1.2-win-exif-rc3"
MAX_BYTES = 256 * (1 << 20)
MAX_JPEG = 128 * (1 << 20)
IDENT = re.compile(r"[A-Za-z0-9._:-]{1,96}\Z")
HASH = re.compile(r"[a-f0-9]{64}\Z")
EXT = {".arw", ".dng", ".cr2", ".cr3", ".nef", ".raf"}

class Hold(ValueError): pass
def need(ok, code):
    if not ok: raise Hold(code)
def jsonb(x): return json.dumps(x, sort_keys=True, separators=(",",":"), allow_nan=False).encode()
def sha(b): return hashlib.sha256(b).hexdigest()
def digest(x): return sha(jsonb(x))
def ident(x): return isinstance(x,str) and bool(IDENT.fullmatch(x))
def hash_ok(x): return isinstance(x,str) and bool(HASH.fullmatch(x))
def leaf_ok(x):
    return isinstance(x,str) and bool(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,95}",x)) and Path(x).suffix.lower() in EXT and not re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])",x.split(".")[0])
def unique_pairs(pairs):
    d=dict(pairs);need(len(d)==len(pairs),"DUPLICATE_JSON_KEY");return d
def check_number(x,lo,hi): return type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi
def mono(): return time.perf_counter()
def fsync_dir(p):
    if os.name=="posix":
        fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)

def safe_root(p, *, allow_missing=False):
    p=Path(p).absolute()
    need(p.resolve()==p,"ROOT_ALIAS")
    if allow_missing: p.mkdir(parents=True,exist_ok=True)
    need(p.is_dir() and p.resolve()==p,"ROOT_INVALID")
    return p

def read_stable(root, name, bound, expected=None, expected_len=None, copy=None):
    # Only a single direct leaf inside an explicitly approved private root.
    need(leaf_ok(name) and Path(name).name==name,"SOURCE_PATH")
    p=root/name
    try:
        fd=os.open(p,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
        with os.fdopen(fd,"rb") as f:
            start=os.fstat(f.fileno())
            def signature(s): return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_mode,s.st_nlink)
            need(stat.S_ISREG(start.st_mode) and start.st_nlink==1 and 0<start.st_size<=bound,"SOURCE_TYPE_SIZE")
            need(signature(start)==signature(p.lstat()),"SOURCE_IDENTITY")
            h=hashlib.sha256(); total=0
            while b:=f.read(1<<20):
                h.update(b); total+=len(b)
                need(total<=bound,"SOURCE_SIZE_LIMIT")
                if copy is not None: copy.write(b)
            need(signature(start)==signature(os.fstat(f.fileno()))==signature(p.lstat()),"SOURCE_CHANGED")
            result=h.hexdigest()
            need(expected is None or result==expected,"SOURCE_SHA")
            need(expected_len is None or total==expected_len,"SOURCE_BYTES")
            return result,total
    except OSError as e:
        raise Hold("SOURCE_IO") from e

def validate(manifest):
    need(type(manifest) is dict and set(manifest)=={"schema","scope","contract_revision","sessions","frames"},"MANIFEST_KEYS")
    need(manifest["schema"]==SCHEMA and manifest["scope"] in ("generated","public-cc0-fixture") and ident(manifest["contract_revision"]),"MANIFEST_SCOPE")
    sessions=manifest["sessions"]; frames=manifest["frames"]
    need(type(sessions) is list and type(frames) is list and 0<len(sessions)<=1000 and 0<len(frames)<=10000,"MANIFEST_SIZE")
    bysid={}; bycap={}; sources=set(); originals=set(); previews=set();leaves=set(); selected=set(); jobs=[]
    for s in sessions:
        need(type(s) is dict and set(s)=={"source_session_id","confirmed","selected","main"} and ident(s["source_session_id"]) and s["confirmed"] is True,"SESSION")
        ids=s["selected"]
        need(type(ids) is list and len(ids)==3 and all(ident(x) for x in ids) and len(set(ids))==3 and s["main"] in ids and not (selected & set(ids)),"SELECTION")
        need(s["source_session_id"] not in bysid,"DUP_SESSION")
        selected.update(ids);bysid[s["source_session_id"]]=s
    for r in frames:
        need(type(r) is dict and set(r)=={"event","original","category","required","recipe"},"FRAME_KEYS")
        e=r["event"]; o=r["original"]
        need(type(e) is dict and e.get("version")==1 and e.get("mime")=="image/jpeg","EVENT")
        need(all(ident(e.get(k)) for k in ("source_session_id","capture_id","generation")),"EVENT_ID")
        need(hash_ok(e.get("sha256")) and e["sha256"]==e.get("source_id") and e["sha256"] not in previews,"PREVIEW_DIGEST")
        previews.add(e["sha256"])
        sid,cid=e["source_session_id"],e["capture_id"]
        need(sid in bysid and cid not in bycap,"SESSION_CAPTURE_BINDING")
        need(type(o) is dict and set(o)=={"capture_id","source_session_id","original_id","source_sha","source_bytes","leaf","binding"},"ORIGINAL_FIELDS")
        need(ident(e.get("original_id")) and e["original_id"]==o["original_id"] and sid==o["source_session_id"] and cid==o["capture_id"],"ORIGINAL_CORRELATION_HOLD")
        need(o["binding"]=="EXPLICIT_VERIFIED_SOURCE_RECORD","ORIGINAL_CORRELATION_HOLD")
        need(hash_ok(o["source_sha"]) and o["source_sha"]!=e["sha256"] and o["source_sha"] not in sources and o["original_id"] not in originals,"ORIGINAL_DUP_OR_PREVIEW")
        need(leaf_ok(o["leaf"]) and o["leaf"].casefold() not in leaves and type(o["source_bytes"]) is int and 0<o["source_bytes"]<=MAX_BYTES,"ORIGINAL_TYPE")
        leaves.add(o["leaf"].casefold())
        need(r["category"] in ("portrait","group","teacher","general") and type(r["required"]) is bool,"CONTRACT_CATEGORY")
        recipe=r["recipe"]
        need(type(recipe) is dict and set(recipe)=={"version","mode","wb","ev","reference"} and recipe["version"]==1 and recipe["mode"]=="BASELINE_ONLY" and recipe["ev"]==0 and ident(recipe["reference"]),"RECIPE_NOT_BASELINE")
        need(type(recipe["wb"]) is list and len(recipe["wb"])==4 and all(check_number(x,.001,10) for x in recipe["wb"]),"WB")
        sources.add(o["source_sha"]); originals.add(o["original_id"]);bycap[cid]=r
        if r["required"]:
            payload={"version":1,"contract_revision":manifest["contract_revision"],"scope":manifest["scope"],"capture_id":cid,"source_session_id":sid,"source_id":e["source_id"],"generation":e["generation"],"original":o,"category":r["category"],"recipe":recipe,"selected":cid in selected,"main":cid==bysid[sid]["main"]}
            payload["recipe_sha"]=digest(recipe);payload["key"]=digest(payload)
            jobs.append(payload)
    for sid,s in bysid.items():
        for cid in s["selected"]:
            need(cid in bycap and bycap[cid]["event"]["source_session_id"]==sid and bycap[cid]["category"]=="portrait" and bycap[cid]["required"],"SELECTION_BINDING")
    return jobs

def proof(data, size, metadata):
    need(0<len(data)<=MAX_JPEG and data[-2:]==b"\xff\xd9","JPEG_LENGTH")
    try:
        with Image.open(io.BytesIO(data),formats=["JPEG"]) as im:
            im.load()
            need(im.format=="JPEG" and im.mode=="RGB" and tuple(size)==im.size and max(im.size)<=5000 and im.bits==8,"GEOMETRY_5000_HOLD")
            need(JpegImagePlugin.get_sampling(im)==0 and im.quantization=={0:[1]*64,1:[1]*64},"Q100_444")
            ex=im.getexif()
            need(ex.get(274)==1 and set(ex)<={274,34665} and ex.get_ifd(34665)=={int(k):v for k,v in metadata.items()},"EXIF_PARITY")
            icc=im.info.get("icc_profile",b"")
            need(sha(icc)==ICC_PIN,"ICC")
            return {"output_sha":sha(data),"pixel_sha":sha(im.tobytes()),"icc_sha":sha(icc),"exif_sha":sha(im.info.get("exif",b"")),"geometry":list(im.size),"bytes":len(data),"capture_exif":{str(k):v for k,v in metadata.items()}}
    except OSError as e: raise Hold("JPEG_DECODE") from e

class Engine:
    def __init__(self, engine_dir):
        self.root=safe_root(engine_dir)
        for name,pin in {"raw_contract.py":"7c28728865ba588dfbd4a673cf76b87c0d0a0f61f1e485e6c06d761ce1969310","unit_raw.lock.json":"6ef604649b97bed89c629b54048f6cbecb223e2cef2f4a095218d3ee7da4cb8f"}.items():
            need(sha((self.root/name).read_bytes())==pin,"ENGINE_CONTRACT_DIGEST")
        sys.path.insert(0,str(self.root))
        import raw_contract
        # verify is the existing engine boundary. Never bypass it.
        need(Path(raw_contract.__file__).resolve()==self.root/"raw_contract.py","ENGINE_PATH")
        self.engine=raw_contract.verify()
        need(self.engine.API==ENGINE_API,"ENGINE_API")
        self.version={k:importlib.metadata.version(k) for k in ("numpy","pillow","rawpy","tifffile")}
    def render(self,path,recipe):
        import rawpy
        # Demosaic and encode exactly once using native geometry; larger
        # sources need a separately qualified 5000px adapter BEFORE encode.
        t=mono()
        try:
            with rawpy.imread(str(path)) as raw:
                size=(raw.sizes.width,raw.sizes.height)
                if raw.sizes.flip in (5,6):size=size[::-1]
            need(max(size)<=5000,"MASTER_5000_SINGLE_ENCODE_HOLD")
            meta=self.engine.capture(path)
            need(36867 in meta,"CAPTURE_EXIF_HOLD")
            data,geom=self.engine.render(path,{"wb":recipe["wb"],"ev":recipe["ev"]})
            need(tuple(geom)==size,"NATIVE_GEOMETRY")
            self.engine.inspect(data,geom)
        except (rawpy.LibRawDataError,rawpy.LibRawFileUnsupportedError,rawpy.LibRawIOError) as e: raise Hold("RAW_CODEC_HOLD") from e
        except ValueError as e:
            if isinstance(e,Hold):raise
            raise Hold("ENGINE_OR_METADATA_HOLD") from e
        return data,proof(data,size,meta),mono()-t

def render_job(root, work, engine, job):
    start=mono(); o=job["original"]
    with tempfile.TemporaryDirectory(dir=work,prefix=".snapshot-") as tmp:
        snapshot=Path(tmp)/("source"+Path(o["leaf"]).suffix.lower())
        with snapshot.open("xb") as f:
            read_stable(root,o["leaf"],MAX_BYTES,o["source_sha"],o["source_bytes"],f)
            f.flush();os.fsync(f.fileno())
        copied=mono()-start
        data,p,render_s=engine.render(snapshot,job["recipe"])
        read_stable(root,o["leaf"],MAX_BYTES,o["source_sha"],o["source_bytes"])
    return data,{**p,"version":1,"capture_id":job["capture_id"],"source_session_id":job["source_session_id"],"source_id":job["source_id"],"source_sha":o["source_sha"],"source_bytes":o["source_bytes"],"original_id":o["original_id"],"recipe":job["recipe_sha"],"contract_revision":job["contract_revision"],"category":job["category"],"main":job["main"],"selected":job["selected"],"job_key":job["key"],"engine":ENGINE_API,"engine_commit":PIN,"retouch":"OFF_UNQUALIFIED","quality":"HOLD_UNCALIBRATED","delivery_authorized":False,"copy_s":copied,"render_inspect_s":render_s,"worker_s":mono()-start}

@contextlib.contextmanager
def lease(root):
    # Local trusted private test directory, single coordinator across processes.
    fd=os.open(root/"coordinator.lock",os.O_RDWR|os.O_CREAT|getattr(os,"O_NOFOLLOW",0),0o600)
    f=os.fdopen(fd,"r+b")
    need(stat.S_ISREG(os.fstat(fd).st_mode) and os.fstat(fd).st_nlink==1,"LEASE_PATH")
    try:
        if os.name=="posix":
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        elif os.name=="nt":
            import msvcrt
            f.write(b"0");f.flush();f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:raise Hold("LEASE_PLATFORM")
        yield
    finally:f.close()

def write_stage(path,data):
    with path.open("xb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    fsync_dir(path.parent)

def file_body(p):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=MAX_JPEG,"OUTPUT_PATH")
    return p.read_bytes()

class Queue:
    def __init__(self, root, output):
        self.root=safe_root(root);self.out=safe_root(output,allow_missing=True)
        need(self.out!=self.root and not self.out.is_relative_to(self.root),"OUTPUT_NOT_SOURCE")
    def run(self, manifest, engine, workers=1, fault=False, retry=False):
        need(type(workers) is int and 1<=workers<=2,"WORKERS")
        jobs=validate(manifest); start=mono()
        with lease(self.out):
            for name in ("queue.sqlite","queue.sqlite-wal","queue.sqlite-shm","queue.sqlite-journal"):
                p=self.out/name
                if p.exists() or p.is_symlink():
                    s=p.lstat();need(stat.S_ISREG(s.st_mode) and s.st_nlink==1,"DB_PATH")
            with contextlib.closing(sqlite3.connect(self.out/"queue.sqlite")) as db:
                db.row_factory=sqlite3.Row
                db.execute("pragma journal_mode=WAL");db.execute("pragma synchronous=FULL")
                db.execute("create table if not exists jobs(k text primary key, capture text, rev text, payload text, state text, proof text, reason text, attempts integer default 0, unique(capture,rev))")
                with db:
                    for j in jobs:
                        old=db.execute("select k,payload from jobs where capture=? and rev=?",(j["capture_id"],j["contract_revision"])).fetchone()
                        need(old is None or (old["k"]==j["key"] and old["payload"]==jsonb(j).decode()),"IMMUTABLE_JOB_CONFLICT")
                        db.execute("insert or ignore into jobs values(?,?,?,?, 'PENDING',null,null,0)",(j["key"],j["capture_id"],j["contract_revision"],jsonb(j).decode()))
                    db.execute("update jobs set state='PENDING' where state='RUNNING'")
                runrows=[]; cold=[]
                for j in jobs:
                    row=db.execute("select * from jobs where k=?",(j["key"],)).fetchone()
                    if row["state"] in ("STAGED","READY") or (retry and row["state"]=="HOLD" and row["proof"] is not None):
                        try:
                            self.finish(db,j,json.loads(row["proof"]),fault=False)
                            runrows.append({"key":j["key"],"action":"RECONCILED"})
                        except Hold as e:self.hold(db,j,str(e),keep_proof=True)
                    elif row["state"]=="PENDING" or (retry and row["state"]=="HOLD" and row["proof"] is None):
                        cold.append(j)
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    # Keep at most 'workers' full-resolution JPEGs in memory.
                    for off in range(0,len(cold),workers):
                        batch=cold[off:off+workers]
                        with db:
                            for j in batch:db.execute("update jobs set state='RUNNING',attempts=attempts+1,reason=null where k=?",(j["key"],))
                        futures=[pool.submit(render_job,self.root,self.out,engine,j) for j in batch]
                        for j,fut in zip(batch,futures):
                            try:
                                data,p=fut.result()
                                stage=self.out/(j["key"]+".stage")
                                # Unpublished old stage never blindly reused.
                                if stage.exists() or stage.is_symlink():
                                    need(file_body(stage)==data,"UNPROVEN_STAGE_EXISTS")
                                else:write_stage(stage,data)
                                with db:db.execute("update jobs set state='STAGED',proof=? where k=?",(jsonb(p).decode(),j["key"]))
                                self.finish(db,j,p,fault=fault)
                                runrows.append({"key":j["key"],"action":"RENDERED"})
                            except Hold as e:self.hold(db,j,str(e),keep_proof=True)
                            except Exception as e:self.hold(db,j,"WORKER_"+type(e).__name__,keep_proof=True)
                rows=[dict(db.execute("select k,state,proof,reason,attempts from jobs where k=?",(j["key"],)).fetchone()) for j in jobs]
                for r in rows:
                    if r["proof"]:r["proof"]=json.loads(r["proof"])
                return {"schema":SCHEMA,"wall_s":mono()-start,"workers":workers,"actions":runrows,"rows":rows,"production":False,"human_minutes":None,"remote_uploads":0}
    def hold(self,db,j,reason,keep_proof=True):
        with db:db.execute("update jobs set state='HOLD',reason=? where k=?",(reason,j["key"]))
    def finish(self,db,j,p,fault=False):
        o=j["original"]; stage=self.out/(j["key"]+".stage"); final=self.out/(j["key"]+".jpg")
        start=mono()
        expected={"version":1,"capture_id":j["capture_id"],"source_session_id":j["source_session_id"],"source_id":j["source_id"],"source_sha":o["source_sha"],"source_bytes":o["source_bytes"],"original_id":o["original_id"],"recipe":j["recipe_sha"],"contract_revision":j["contract_revision"],"category":j["category"],"main":j["main"],"selected":j["selected"],"job_key":j["key"],"engine":ENGINE_API,"engine_commit":PIN,"retouch":"OFF_UNQUALIFIED","quality":"HOLD_UNCALIBRATED","delivery_authorized":False}
        need(all(type(p.get(k)) is type(v) and p.get(k)==v for k,v in expected.items()),"RECEIPT_BINDING_HOLD")
        read_stable(self.root,o["leaf"],MAX_BYTES,o["source_sha"],o["source_bytes"])
        chosen=final if final.exists() else stage
        actual=proof(file_body(chosen),p["geometry"],p["capture_exif"])
        need(all(actual[k]==p[k] for k in actual),"OUTPUT_PROOF_HOLD")
        if not final.exists():
            need(not final.is_symlink(),"OUTPUT_PATH")
            try:os.link(stage,final)  # atomic, no overwrite
            except OSError as e:raise Hold("PUBLISH_HOLD") from e
            fsync_dir(self.out)
        need(sha(file_body(final))==p["output_sha"],"OUTPUT_SHA")
        if fault:os._exit(77) # test-only simulated process crash after link.
        read_stable(self.root,o["leaf"],MAX_BYTES,o["source_sha"],o["source_bytes"])
        p.setdefault("verify_publish_s",mono()-start)
        p["path"]=final.name
        with db:db.execute("update jobs set state='READY',proof=?,reason=null where k=?",(jsonb(p).decode(),j["key"]))
        # Source files and already published output never deleted.
        if stage.exists() and not stage.is_symlink():stage.unlink();fsync_dir(self.out)

def main():
    p=argparse.ArgumentParser();p.add_argument("manifest");p.add_argument("source_dir");p.add_argument("output_dir");p.add_argument("engine_dir");p.add_argument("--workers",type=int,default=1);p.add_argument("--retry-held",action="store_true");p.add_argument("--fault-after-publish",action="store_true");a=p.parse_args()
    try:
        manifest=json.loads(Path(a.manifest).read_bytes(),object_pairs_hook=unique_pairs)
        # No production flag or customer scope in this pilot.
        validate(manifest)
        eng=Engine(a.engine_dir)
        out=Queue(a.source_dir,a.output_dir).run(manifest,eng,a.workers,a.fault_after_publish,a.retry_held)
    except (Hold,ValueError,OSError) as e:
        out={"schema":SCHEMA,"status":"HOLD","reason":str(e) if isinstance(e,Hold) else "ENGINE_LOCK_OR_MANIFEST_HOLD","production":False}
    print(json.dumps(out,sort_keys=True))
    return 0 if "rows" in out and all(x["state"]=="READY" for x in out["rows"]) else 2
if __name__=="__main__":sys.exit(main())
