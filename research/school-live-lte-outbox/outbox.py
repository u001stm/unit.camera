"""UNIT.CAMERA P0 durable export queue, MOCK ONLY (no external network/provider)."""
from __future__ import annotations
import hashlib, io, json, re, sqlite3, time, uuid, http.client
from pathlib import Path
from urllib.parse import urlencode
from PIL import Image
from PIL.JpegImagePlugin import get_sampling

VERSION = "unit.camera.outbox.v1"
MAX_BYTES = 8 * 1024 * 1024  # laboratory transport bound, not actual provider limit
ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
HEX = re.compile(r"^[a-f0-9]{64}$")
SEG = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
FILE = re.compile(r"^[A-Za-z0-9_-]{1,128}\.jpg$")
def sha(b): return hashlib.sha256(b).hexdigest()
def canon(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True)
def valid_id(s): return isinstance(s,str) and ID.fullmatch(s)
def valid_hash(s): return isinstance(s,str) and HEX.fullmatch(s)

class Refusal(ValueError): pass
def require(ok, reason):
    if not ok: raise Refusal(reason)

def checked_destination(path,root):
    require(isinstance(path,str) and isinstance(root,str) and root.startswith("disk:/mock-unit/"),"DESTINATION")
    require(root.endswith("/") and path.startswith(root),"DESTINATION_SCOPE")
    parts=path[len("disk:/"):].split("/")
    require(len(parts)>=4 and all(SEG.fullmatch(p) for p in parts[:-1]) and FILE.fullmatch(parts[-1]),"DESTINATION_SYNTAX")
    return path

def inspect_jpeg(data):
    require(isinstance(data,bytes) and 0<len(data)<=MAX_BYTES,"LOCAL_PAYLOAD_BOUND")
    require(data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"),"JPEG_FRAMING")
    with Image.open(io.BytesIO(data)) as im:
        require(im.format=="JPEG" and im.mode=="RGB","JPEG_MODE")
        require(0<im.width<=5000 and 0<im.height<=5000 and get_sampling(im)==0,"JPEG_GEOMETRY_SAMPLING")
        icc=im.info.get("icc_profile")
        require(bool(icc) and im.getexif().get(274)==1,"JPEG_PROFILE_ORIENTATION")
        exif=im.info.get("exif")
        require(bool(exif),"JPEG_EXIF")
        im.load()
        return {"output_sha256":sha(data),"bytes":len(data),"pixel_sha256":sha(im.tobytes()),
                "width":im.width,"height":im.height,"icc_sha256":sha(icc),"exif_sha256":sha(exif)}

def policy(account="fixture-account",root="disk:/mock-unit/fixture-order/",revision="fixture-policy-v1",
           approval_id="fixture-consent-v1"):
    return dict(provider="mock-yandex",account=account,root=root,policy_revision=revision,approval_id=approval_id,
                synthetic_only=True,approved=True)

def key_for(m):
    return sha(canon([m[k] for k in ("source_sha256","recipe_sha256","output_sha256","destination")]).encode())

def validate(m,data,p):
    require(m.get("schema")==VERSION and m.get("synthetic_only") is True and p["synthetic_only"] is True,
            "SCHEMA_OR_NON_SYNTHETIC")
    require(p["approved"] is True and m.get("declared_consent") is True,"CONSENT_HOLD")
    require(all(m.get(k)==p[k] for k in ("provider","account","policy_revision","approval_id")),"POLICY_MISMATCH")
    require(m["provider"]=="mock-yandex","MOCK_ONLY")
    checked_destination(m.get("destination"),p["root"])
    require(all(valid_id(m.get(k)) for k in ("capture_id","session_id","roster_revision","category","approval_id")),"IDENTITY")
    require(all(valid_hash(m.get(k)) for k in ("source_sha256","recipe_sha256","output_sha256","pixel_sha256","icc_sha256","exif_sha256")),"HASH_FORMAT")
    require(m.get("verified_master") is True and m.get("quality_receipt")=="fixture-exact","UPSTREAM_MASTER_GATE")
    info=inspect_jpeg(data)
    require(all(m.get(k)==v for k,v in info.items()),"OUTPUT_PARITY")
    return key_for(m), info

def connect_db(path):
    db=sqlite3.connect(str(path),timeout=2,isolation_level=None)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA foreign_keys=ON")
    return db

class Outbox:
    """One logical worker, durable claims and fenced commits. Paths/DB in trusted private scratch."""
    def __init__(self, path, p=None, max_spool=64*1024*1024, clock=time.time):
        self.db=connect_db(path); self.p=dict(p or policy()); self.max_spool=max_spool; self.clock=clock
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS job(
          key TEXT PRIMARY KEY, dest TEXT NOT NULL UNIQUE, scope TEXT NOT NULL,
          meta TEXT NOT NULL, data BLOB NOT NULL, size INTEGER NOT NULL,
          state TEXT NOT NULL, reason TEXT, ready REAL NOT NULL, due REAL NOT NULL,
          attempt INTEGER NOT NULL DEFAULT 0, owner TEXT, epoch INTEGER NOT NULL DEFAULT 0,
          lease_until REAL NOT NULL DEFAULT 0, receipt TEXT, verified REAL, sent_bytes INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS scope_hold(scope TEXT PRIMARY KEY, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS event(id INTEGER PRIMARY KEY, key TEXT NOT NULL REFERENCES job(key),
          at REAL NOT NULL, state TEXT NOT NULL, reason TEXT, epoch INTEGER NOT NULL);
        """)
    def close(self): self.db.close()
    @property
    def scope(self): return canon([self.p[k] for k in ("provider","account","root","policy_revision","approval_id")])
    def begin(self): self.db.execute("BEGIN IMMEDIATE")
    def enqueue(self,m,data):
        key,info=validate(m,data,self.p)
        t=self.clock(); buf=canon(m)
        self.begin()
        try:
            old=self.db.execute("SELECT key,meta,state FROM job WHERE dest=?",(m["destination"],)).fetchone()
            if old:
                require(old["key"]==key and old["meta"]==buf,"DESTINATION_CONFLICT")
                self.db.execute("COMMIT")
                return {"key":key,"state":old["state"],"duplicate":True}
            used=self.db.execute("SELECT coalesce(sum(size),0) FROM job").fetchone()[0]
            require(used+len(data)<=self.max_spool,"LOCAL_QUOTA_RETRY_UPSTREAM")
            self.db.execute("INSERT INTO job(key,dest,scope,meta,data,size,state,ready,due) VALUES(?,?,?,?,?,?, 'READY',?,?)",
                            (key,m["destination"],self.scope,buf,data,len(data),t,t))
            self.db.execute("INSERT INTO event(key,at,state,epoch) VALUES(?,?,'READY',0)",(key,t))
            self.db.execute("COMMIT")
            return {"key":key,"state":"READY","duplicate":False}
        except BaseException:
            self.db.execute("ROLLBACK") if self.db.in_transaction else None; raise
    def status(self):
        return [dict(x) for x in self.db.execute("""SELECT key,dest,state,reason,ready,due,attempt,epoch,verified,
           receipt,sent_bytes,size,(SELECT reason FROM scope_hold h WHERE h.scope=job.scope) AS scope_hold
           FROM job ORDER BY ready,key""")]
    def claim(self,owner,lease=120):
        t=self.clock(); self.begin()
        try:
            # Unknown crash effects reconciled before any further PUT.
            self.db.execute("""UPDATE job SET state='UNCERTAIN', reason='LEASE_EXPIRED', owner=NULL, due=?
                              WHERE state='LEASED' AND lease_until<=? AND scope=?""",(t,t,self.scope))
            x=self.db.execute("""SELECT * FROM job WHERE scope=? AND state IN ('READY','RETRY','UNCERTAIN') AND due<=?
                          AND NOT EXISTS(SELECT 1 FROM scope_hold WHERE scope=job.scope) ORDER BY ready,key LIMIT 1""",
                              (self.scope,t)).fetchone()
            if not x:
                self.db.execute("COMMIT"); return None
            epoch=x["epoch"]+1
            self.db.execute("UPDATE job SET owner=?,epoch=?,lease_until=?,state='LEASED',attempt=attempt+1 WHERE key=?",
                            (owner,epoch,t+lease,x["key"]))
            self.db.execute("INSERT INTO event(key,at,state,epoch) VALUES(?,?,'LEASED',?)",(x["key"],t,epoch))
            self.db.execute("COMMIT")
            return dict(x)|dict(owner=owner,epoch=epoch,attempt=x["attempt"]+1,lease_until=t+lease)
        except BaseException: self.db.execute("ROLLBACK") if self.db.in_transaction else None; raise
    def finish(self,x,state,reason=None,delay=0,receipt=None,sent=0,scope_hold=False):
        t=self.clock()
        self.begin()
        try:
            # Epoch fencing prevents a stale worker from marking an object verified.
            cur=self.db.execute("""UPDATE job SET state=?,reason=?,due=?,receipt=?,verified=?,owner=NULL,sent_bytes=sent_bytes+?
                 WHERE key=? AND state='LEASED' AND owner=? AND epoch=? AND lease_until>?""",
                (state,reason,t+delay,canon(receipt) if receipt else None,t if state=="VERIFIED" else None,sent,
                 x["key"],x["owner"],x["epoch"],t))
            if not cur.rowcount:
                self.db.execute("ROLLBACK"); return False
            if scope_hold: self.db.execute("INSERT OR IGNORE INTO scope_hold VALUES(?,?)",(x["scope"],reason))
            self.db.execute("INSERT INTO event(key,at,state,reason,epoch) VALUES(?,?,?,?,?)",(x["key"],t,state,reason,x["epoch"]))
            self.db.execute("COMMIT")
            return True
        except BaseException: self.db.execute("ROLLBACK") if self.db.in_transaction else None; raise

class LoopbackProvider:
    """Concrete HTTP client, only hardcoded IPv4 loopback. No redirects or credentials from env."""
    def __init__(self,port,token,mbit=20, timeout=15):
        require(type(port) is int and 1024<=port<=65535,"PORT")
        require(isinstance(token,str) and len(token)>=16 and token.isascii(),"MOCK_TOKEN")
        require(0<mbit<=20,"LAB_RATE")
        self.port=port; self.token=token; self.rate=mbit*1_000_000/8; self.timeout=timeout
        self.sent=0; self.received=0
    def call(self, method,dest, data=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=self.timeout)
        before=self.sent
        try:
            conn.putrequest(method,"/object?"+urlencode({"path":dest}))
            conn.putheader("Authorization","Fixture "+self.token)
            conn.putheader("Connection","close")
            if data is not None:
                conn.putheader("Content-Length",str(len(data)))
                conn.putheader("X-Content-SHA256",sha(data))
                conn.putheader("If-None-Match","*")
            conn.endheaders()
            if data is not None:
                start=time.monotonic()
                for i in range(0,len(data),4096):
                    chunk=data[i:i+4096]
                    # Pace before sending, includes the last chunk. Not real LTE.
                    remaining=(i+len(chunk))/self.rate-(time.monotonic()-start)
                    if remaining>0: time.sleep(remaining)
                    conn.send(chunk); self.sent+=len(chunk)
            response=conn.getresponse()
            body=response.read(MAX_BYTES+1)
            require(len(body)<=MAX_BYTES,"REMOTE_OVERSIZE")
            self.received+=len(body)
            return response.status,dict(response.getheaders()),body,self.sent-before
        finally: conn.close()

class Worker:
    def __init__(self,outbox,provider,owner=None,lease=120,max_attempts=5):
        self.q=outbox; self.p=provider; self.owner=owner or uuid.uuid4().hex
        self.lease=lease; self.max_attempts=max_attempts
    def step(self,after_put=None):
        x=self.q.claim(self.owner,self.lease)
        if x is None: return False
        m=json.loads(x["meta"]); data=x["data"]; start=self.p.sent
        def finish(state,reason=None,delay=0,receipt=None,scope=False):
            return self.q.finish(x,state,reason,delay,receipt,self.p.sent-start,scope)
        def retry(reason,headers=None,unknown=False):
            if x["attempt"]>=self.max_attempts: return finish("HOLD","RETRY_EXHAUSTED:"+reason)
            delay=min(60,2**(x["attempt"]-1))
            if headers:
                ra=headers.get("Retry-After")
                if ra is not None and ra.isdigit(): delay=max(delay,int(ra))
            return finish("UNCERTAIN" if unknown else "RETRY",reason,delay)
        def handle(status,headers,unknown=False):
            if status in (401,403,507): return finish("HOLD","PROVIDER_"+str(status),scope=True)
            if status in (408,429,500,502,503,504,202): return retry("HTTP_"+str(status),headers,unknown)
            if status in (409,412): return retry("RECONCILE_CONFLICT",headers,True)
            return finish("HOLD","UNSUPPORTED_HTTP_"+str(status))
        def readback():
            status,headers,body,_=self.p.call("GET",x["dest"])
            if status==200:
                if len(body)!=x["size"] or sha(body)!=m["output_sha256"]:
                    finish("HOLD","REMOTE_BYTES_CONFLICT"); return None
                try: info=inspect_jpeg(body)
                except Exception: finish("HOLD","REMOTE_DECODE"); return None
                if any(m.get(k)!=v for k,v in info.items()):
                    finish("HOLD","REMOTE_METADATA_CONFLICT"); return None
                receipt={"schema":VERSION,"state":"VERIFIED","provider":"mock-yandex","key":x["key"],
                         "destination":x["dest"],"source_sha256":m["source_sha256"],"recipe_sha256":m["recipe_sha256"],
                         "capture_id":m["capture_id"],"session_id":m["session_id"],"roster_revision":m["roster_revision"],
                         "policy_revision":m["policy_revision"],"category":m["category"],"verified_by":"full_original_GET",**info}
                # Actual original bytes read back, never metadata-only or a preview.
                receipt.update(version=1,source_session_id=m["session_id"],source_sha=m["source_sha256"],
                               output_sha=m["output_sha256"],remote_sha=sha(body),remote_bytes=len(body),
                               recipe=m["recipe_sha256"],path=x["dest"],idempotency_key=x["key"],mock=True,
                               account=m["account"],approval_id=m["approval_id"])
                finish("VERIFIED",receipt=receipt); return None
            if status==404: return True
            handle(status,headers,True); return None
        try:
            validate(m,data,self.q.p)
            if not readback(): return True
            status,headers,body,_=self.p.call("PUT",x["dest"],data)
            if after_put: after_put(status)
            if status in (200,201,204,409,412):
                if readback(): retry("OBJECT_ABSENT_AFTER_PUT",{},True)
            else: handle(status,headers,True)
        except (OSError,http.client.HTTPException,TimeoutError) as e:
            retry("NETWORK_"+type(e).__name__,{},True)
        except Refusal as e: finish("HOLD",str(e))
        return True
