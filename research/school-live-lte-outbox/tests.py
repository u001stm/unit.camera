import unittest,tempfile,pathlib,sys,os,time,subprocess,sqlite3,copy,json,threading
from outbox import *
from fixtures import fixture
from mock_provider import LocalProvider

class FClock:
    def __init__(self):self.time=1000000.0
    def __call__(self):return self.time
    def advance(self,d):self.time+=d

class Test(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d=pathlib.Path(self.tmp.name);self.c=FClock()
        self.pr=LocalProvider(self.d/'remote.db');self.addCleanup(self.pr.close)
        self.q=Outbox(self.d/'local.db',clock=self.c);self.addCleanup(self.q.close)
        self.client=LoopbackProvider(self.pr.port,self.pr.token,20)
        self.w=Worker(self.q,self.client,lease=10)
        self.m,self.b=fixture(0); self.dest=self.m["destination"]
    def row(self):return self.q.status()[0]
    def enq(self): return self.q.enqueue(self.m,self.b)
    def advance_retry(self):
        self.c.advance(max(0,self.row()["due"]-self.c())+.001)
    def assert_verified(self,m=None,b=None):
        m=m or self.m;b=b or self.b
        row=next(x for x in self.q.status() if x["dest"]==m["destination"])
        self.assertEqual(row["state"],"VERIFIED")
        r=json.loads(row["receipt"])
        self.assertEqual(r["source_session_id"],m["session_id"])
        self.assertEqual(r["source_sha"],m["source_sha256"])
        self.assertEqual(r["output_sha"],sha(b)); self.assertEqual(r["remote_sha"],sha(b))
        self.assertEqual(r["remote_bytes"],len(b)); self.assertTrue(r["mock"])
        self.assertEqual(r["idempotency_key"],sha(canon([r["source_sha"],r["recipe"],r["output_sha"],r["path"]]).encode()))
        self.assertEqual(self.pr.truth()[row["dest"]]["sha256"],sha(b))
    def test_exact_and_duplicate(self):
        first=self.enq();self.assertTrue(self.q.enqueue(self.m,self.b)["duplicate"]);self.assertTrue(self.w.step())
        self.assert_verified();self.assertFalse(self.w.step());self.assertEqual(self.client.sent,len(self.b))
        self.assertEqual(self.q.enqueue(self.m,self.b)["key"],first["key"])
    def test_conflicting_same_dest_session(self):
        self.enq()
        wrong=self.m|{"session_id":"other"}
        with self.assertRaisesRegex(Refusal,"DESTINATION_CONFLICT"):self.q.enqueue(wrong,self.b)
        m2,b2=fixture(1);m2["destination"]=self.dest
        with self.assertRaisesRegex(Refusal,"DESTINATION_CONFLICT"):self.q.enqueue(m2,b2)
        self.assertEqual(len(self.q.status()),1)
    def test_preexisting_same_no_resend(self):
        self.pr.seed(self.dest,self.b);self.enq();self.w.step();self.assert_verified()
        self.assertEqual(self.client.sent,0)
    def test_preexisting_different_never_overwrite(self):
        _,b2=fixture(1);self.pr.seed(self.dest,b2);self.enq();self.w.step()
        self.assertEqual(self.row()["reason"],"REMOTE_BYTES_CONFLICT")
        self.assertEqual(self.row()["state"],"HOLD"); self.assertEqual(self.client.sent,0)
        self.assertEqual(self.pr.truth()[self.dest]["sha256"],sha(b2))
    def test_after_commit_uncertain_no_reupload(self):
        self.pr.add("PUT",self.dest,"drop_after_commit");self.enq();self.w.step()
        self.assertEqual(self.row()["state"],"UNCERTAIN")
        self.advance_retry();self.w.step();self.assert_verified()
        self.assertEqual(self.client.sent,len(self.b))
        self.assertEqual(sum(c["method"]=="PUT" for c in self.pr.calls),1)
    def test_partial_drop_then_retry(self):
        self.pr.add("PUT",self.dest,"drop_partial");self.enq();self.w.step()
        self.assertEqual(self.row()["state"],"UNCERTAIN");self.assertFalse(self.pr.truth())
        self.advance_retry();self.w.step();self.assert_verified()
        self.assertEqual(sum(c["bytes_received"] for c in self.pr.calls),len(self.b)+len(self.b)//2)
        self.assertEqual(sum(c["committed"] for c in self.pr.calls),1)
    def test_429_and_503_backoff(self):
        self.pr.add("GET",self.dest,429,503);self.enq();self.w.step()
        self.assertEqual(self.row()["reason"],"HTTP_429")
        self.assertGreaterEqual(self.row()["due"]-self.c(),7);self.assertFalse(self.w.step())
        self.advance_retry();self.w.step();self.assertEqual(self.row()["reason"],"HTTP_503")
        self.advance_retry();self.w.step();self.assert_verified();self.assertEqual(self.client.sent,len(self.b))
    def test_scope_hard_hold_auth_and_quota(self):
        for code in (401,403,507):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as d:
                p=Path(d);q=Outbox(p/'q.db',clock=self.c); pr=LocalProvider(p/'p.db')
                try:
                    q.enqueue(self.m,self.b);m2,b2=fixture(1);q.enqueue(m2,b2)
                    for m in (self.m,m2):pr.add("GET",m["destination"],code)
                    w=Worker(q,LoopbackProvider(pr.port,pr.token)); w.step()
                    self.assertFalse(w.step());self.assertEqual(len(pr.calls),1)
                    self.assertIn("PROVIDER_"+str(code),{x["scope_hold"] for x in q.status()})
                    self.assertFalse(pr.truth())
                finally:q.close();pr.close()
    def test_30min_blackout_simulated_clock_with_cold_restart(self):
        self.enq();self.pr.offline=True;self.w.step();self.assertFalse(self.pr.truth())
        # Do not poll during known offline state; scheduler can continue to enqueue.
        for i in range(1,10):
            m,b=fixture(i); self.q.enqueue(m,b)
        self.q.close();self.c.advance(1800);self.pr.offline=False
        q=Outbox(self.d/'local.db',clock=self.c)
        try:
            w=Worker(q,LoopbackProvider(self.pr.port,self.pr.token))
            for _ in range(10):self.assertTrue(w.step())
            self.assertEqual(sum(x["state"]=="VERIFIED" for x in q.status()),10)
            self.assertEqual(len(self.pr.truth()),10)
            self.assertGreaterEqual(q.status()[0]["verified"]-q.status()[0]["ready"],1800)
        finally:q.close()
    def test_changed_consent_scope_no_io(self):
        self.enq();q2=Outbox(self.d/'local.db',p=policy()|{"approved":False},clock=self.c)
        try:
            w=Worker(q2,self.client);self.assertTrue(w.step())
            self.assertEqual(q2.status()[0]["reason"],"CONSENT_HOLD")
            self.assertFalse(self.pr.calls)
        finally:q2.close()
    def test_malformed_and_provenance_refused(self):
        for change in ({"declared_consent":False},{"synthetic_only":False},{"verified_master":False},
                       {"destination":"disk:/mock-unit/fixture-order/../bad.jpg"},
                       {"destination":"disk:/mock-unit/other-order/session-0/a.jpg"},
                       {"destination":self.dest.replace("image-0","image%2f0")},
                       {"source_sha256":"not-sha"},{"icc_sha256":"0"*64},{"output_sha256":"0"*64},
                       {"policy_revision":"other"},{"session_id":""}):
            with self.subTest(change=change),self.assertRaises(Refusal):self.q.enqueue(self.m|change,self.b)
        with self.assertRaises(Refusal):self.q.enqueue(self.m,self.b[:-1])
        self.assertFalse(self.q.status());self.assertFalse(self.pr.calls)
    def test_quota_no_partial_ack(self):
        q=Outbox(self.d/'tiny.db',max_spool=len(self.b)-1,clock=self.c)
        try:
            with self.assertRaisesRegex(Refusal,"LOCAL_QUOTA"):q.enqueue(self.m,self.b)
            self.assertFalse(q.status())
        finally:q.close()
    def test_sqlite_full_rollback(self):
        q=Outbox(self.d/'max.db',clock=self.c)
        try:
            n=q.db.execute("PRAGMA page_count").fetchone()[0]
            q.db.execute(f"PRAGMA max_page_count={n}")
            with self.assertRaises(sqlite3.OperationalError) as e:q.enqueue(self.m,self.b)
            self.assertIn("full",str(e.exception).lower())
            self.assertFalse(q.status())
            q.db.execute("PRAGMA max_page_count=10000");q.enqueue(self.m,self.b)
            self.assertEqual(len(q.status()),1)
        finally:q.close()
    def test_fenced_stale_worker(self):
        self.enq();a=self.q.claim("A",1)
        self.c.advance(2);b=self.q.claim("B",10)
        self.assertGreater(b["epoch"],a["epoch"])
        self.assertFalse(self.q.finish(a,"VERIFIED",receipt={"bad":"stale"}))
        self.assertTrue(self.q.finish(b,"RETRY","TEST"))
        self.assertIsNone(self.row()["receipt"])
    def test_retry_bound(self):
        self.pr.add("GET",self.dest,*([503]*6));self.enq()
        for _ in range(5):self.w.step();self.advance_retry()
        self.assertEqual(self.row()["state"],"HOLD");self.assertEqual(self.row()["attempt"],5)
        self.assertFalse(self.w.step());self.assertFalse(self.pr.truth())
    def test_crash_after_commit_actual_process_then_cold_restart(self):
        self.enq()
        cmd=[sys.executable,"-B","-c","from outbox import *;import sys,os;q=Outbox(sys.argv[1],clock=lambda:1000000.0);"
             "w=Worker(q,LoopbackProvider(int(sys.argv[2]),sys.argv[3]),lease=1);w.step(after_put=lambda s:os._exit(23))",
             str(self.d/'local.db'),str(self.pr.port),self.pr.token]
        result=subprocess.run(cmd,timeout=10);self.assertEqual(result.returncode,23)
        self.assertEqual(self.row()["state"],"LEASED");self.assertEqual(self.pr.truth()[self.dest]["sha256"],sha(self.b))
        self.q.close();self.c.advance(2); q=Outbox(self.d/'local.db',clock=self.c)
        try:
            w=Worker(q,self.client);self.assertTrue(w.step());self.assertEqual(q.status()[0]["state"],"VERIFIED")
            self.assertEqual(sum(c["method"]=="PUT" for c in self.pr.calls),1);self.assertEqual(self.client.sent,0)
        finally:q.close()
    def test_no_blocking_local_store_during_slow_transfer(self):
        self.enq();ready=threading.Event();done=threading.Event();error=[]
        # A real separate worker thread has its own DB connection; UI stand-in writes another local table.
        def bg():
            q=Outbox(self.d/'local.db',clock=self.c)
            try:
                p=LoopbackProvider(self.pr.port,self.pr.token,0.1)
                class Signal:
                    sent=0
                    def call(self,m,d,b=None):
                        if m=="PUT":ready.set()
                        v=p.call(m,d,b);self.sent=p.sent;return v
                # During ~2s paced write, no queue transaction is held.
                Worker(q,Signal(),lease=10).step()
            except Exception as e:error.append(str(e))
            finally:q.close();done.set()
        t=threading.Thread(target=bg);t.start()
        self.assertTrue(ready.wait(5))
        sel=connect_db(self.d/'local.db');sel.execute("CREATE TABLE preview_actions(id INTEGER PRIMARY KEY)")
        start=time.monotonic()
        for i in range(10):sel.execute("INSERT INTO preview_actions VALUES(?)",(i,))
        elapsed=time.monotonic()-start
        self.assertFalse(done.is_set());self.assertEqual(sel.execute("SELECT count(*) FROM preview_actions").fetchone()[0],10)
        sel.close();t.join(8);self.assertTrue(done.is_set());self.assertFalse(error)
        self.assertLess(elapsed,1.0) # safety/independence on this host, not UI latency guarantee
        self.assert_verified()

if __name__=="__main__":unittest.main(verbosity=2)
