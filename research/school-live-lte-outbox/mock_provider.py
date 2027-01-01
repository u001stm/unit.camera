"""Durable localhost mock, not Yandex. Persist exact original bytes; no overwrite."""
import hashlib,http.server,sqlite3,threading,socket, secrets, json
from urllib.parse import urlparse,parse_qs
from outbox import MAX_BYTES,checked_destination,Refusal,sha,connect_db

class LocalProvider:
    def __init__(self,path,root="disk:/mock-unit/fixture-order/"):
        self.path=str(path); self.root=root; self.token=secrets.token_hex(16)
        self.lock=threading.Lock(); self.faults={}; self.calls=[]; self.offline=False
        with connect_db(path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS object(dest TEXT PRIMARY KEY,data BLOB NOT NULL,sha TEXT NOT NULL)")
        me=self
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version="HTTP/1.1"
            def log_message(self,*args): pass
            def respond(self,status,body=b"",headers=None):
                self.send_response(status); self.send_header("Content-Length",str(len(body)))
                self.send_header("Connection","close")
                for k,v in (headers or {}).items(): self.send_header(k,v)
                self.end_headers()
                if body:self.wfile.write(body)
                self.close_connection=True
            def record(self,m,d,code,received=0,committed=False):
                with me.lock: me.calls.append({"method":m,"dest":d,"result":str(code),"bytes_received":received,"committed":committed})
            def handle_object(self,m):
                d=parse_qs(urlparse(self.path).query).get("path",[""])[0]
                if self.headers.get("Authorization")!="Fixture "+me.token:
                    self.record(m,d,401); self.respond(401); return
                try:
                    checked_destination(d,me.root)
                    if urlparse(self.path).path!="/object": raise Refusal("PATH")
                except Refusal:
                    self.record(m,d,403); self.respond(403); return
                with me.lock:
                    f=me.faults.get((m,d),[])
                    fault=f.pop(0) if f else None
                    offline=me.offline
                if offline: self.record(m,d,"offline"); self.respond(503); return
                if isinstance(fault,int):
                    self.record(m,d,fault); self.respond(fault,headers={"Retry-After":"7"} if fault==429 else {}); return
                if m=="GET":
                    with connect_db(me.path) as db: row=db.execute("SELECT data FROM object WHERE dest=?",(d,)).fetchone()
                    if row is None: self.record(m,d,404); self.respond(404); return
                    body=row[0]; self.record(m,d,200); self.respond(200,body); return
                if self.headers.get("If-None-Match")!="*":
                    self.record(m,d,428); self.respond(428); return
                try: n=int(self.headers.get("Content-Length","-1"))
                except ValueError: n=-1
                if not 0<n<=MAX_BYTES: self.record(m,d,413); self.respond(413); return
                if fault=="drop_partial":
                    partial=self.rfile.read(max(1,n//2)); self.record(m,d,"drop_partial",len(partial))
                    self.close_connection=True; self.connection.shutdown(socket.SHUT_RDWR); return
                body=self.rfile.read(n)
                if len(body)!=n or self.headers.get("X-Content-SHA256")!=sha(body):
                    self.record(m,d,400,len(body)); self.respond(400); return
                with connect_db(me.path) as db:
                    try: db.execute("INSERT INTO object VALUES(?,?,?)",(d,body,sha(body)))
                    except sqlite3.IntegrityError:
                        self.record(m,d,409,len(body)); self.respond(409); return
                self.record(m,d,"drop_after_commit" if fault=="drop_after_commit" else 201,len(body),True)
                if fault=="drop_after_commit":
                    self.close_connection=True; self.connection.shutdown(socket.SHUT_RDWR); return
                self.respond(201)
            def do_GET(self): self.handle_object("GET")
            def do_PUT(self): self.handle_object("PUT")
        class Server(http.server.ThreadingHTTPServer):
            daemon_threads=True
        self.server=Server(("127.0.0.1",0),Handler)
        self.port=self.server.server_port
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.02},daemon=True)
        self.thread.start()
    def add(self,m,d,*faults):
        with self.lock:self.faults.setdefault((m,d),[]).extend(faults)
    def truth(self):
        # Independent DB read of bytes; not opaque saved receipt hashes.
        with connect_db(self.path) as db:
            return {r[0]:dict(size=len(r[1]),sha256=sha(r[1]),stored_sha256=r[2]) for r in db.execute("SELECT dest,data,sha FROM object")}
    def seed(self,d,data):
        checked_destination(d,self.root)
        with connect_db(self.path) as db:db.execute("INSERT INTO object VALUES(?,?,?)",(d,data,sha(data)))
    def close(self): self.server.shutdown(); self.thread.join(); self.server.server_close()
