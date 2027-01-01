"""Actual pinned engine + generated Bayer fixtures, end-to-end queue regression."""
import copy,io,json,os,sys,tempfile,time,unittest,sqlite3,subprocess,shutil
from pathlib import Path
from PIL import Image,ImageDraw
from master import *
import fixture

ROOT=Path(__file__).resolve().parent
UPSTREAM=Path(os.environ.get("UNIT_RAW_ENGINE",str(ROOT/"upstream"))).absolute()
def fixture_manifest(root,n, *, scope="generated"):
    need(n>=3,"SELECTION_REQUIRES_3")
    job=fixture.make(root,n)
    src=root/"SD"/"DCIM"
    mm={"schema":SCHEMA,"scope":scope,"contract_revision":"fixture-contract-1","sessions":[],"frames":[]}
    for i,p in enumerate(sorted(src.glob("*.DNG"))):
        # Split into <=20 frames per session, no trailing incomplete selection.
        k=min(i//20,(n-3)//20);sid="mock-session-"+str(k)
        cid="mock-capture-"+str(i);oid="mock-original-"+str(i)
        im=Image.new("RGB",(32,24), (i%256,(i*7)%256,(i*13)%256))
        d=ImageDraw.Draw(im);d.text((1,1),str(i),fill="white")
        f=io.BytesIO();im.save(f,"JPEG")
        b=f.getvalue();h=sha(b)
        e={"version":1,"source_session_id":sid,"capture_id":cid,"source_id":h,"sha256":h,"original_id":oid,"mime":"image/jpeg","generation":"fixture-generation","capture_time":None,"transport":"simulated","arrival_ns":i,"issued_ns":i,"bytes":len(b),"correction":None}
        o={"capture_id":cid,"source_session_id":sid,"original_id":oid,"source_sha":sha(p.read_bytes()),"source_bytes":p.stat().st_size,"leaf":p.name,"binding":"EXPLICIT_VERIFIED_SOURCE_RECORD"}
        mm["frames"].append({"event":e,"original":o,"category":"portrait","required":True,"recipe":{"version":1,"mode":"BASELINE_ONLY","wb":[1,1,1,1],"ev":0,"reference":"fixture-baseline"}})
    for sid in sorted(set(x["event"]["source_session_id"] for x in mm["frames"])):
        ids=[x["event"]["capture_id"] for x in mm["frames"] if x["event"]["source_session_id"]==sid]
        mm["sessions"].append({"source_session_id":sid,"confirmed":True,"selected":ids[:3],"main":ids[0]})
    return src,mm

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.engine=Engine(UPSTREAM)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.src,self.m=fixture_manifest(self.root/"fixture",5)
        self.out=self.root/"out"
    def apply(self,**kw):return Queue(self.src,self.out).run(self.m,self.engine,**kw)
    def test_all_contract_required_not_just_selected(self):
        self.m["frames"][3]["category"]="group"
        self.m["frames"][4]["category"]="teacher"
        l=validate(self.m);self.assertEqual(len(l),5)
        r=self.apply();self.assertEqual([a["state"] for a in r["rows"]],["READY"]*5)
        self.assertEqual(sum(x["proof"]["selected"] for x in r["rows"]),3)
        self.assertEqual(sum(x["proof"]["main"] for x in r["rows"]),1)
        self.assertTrue(all(not x["proof"]["delivery_authorized"] for x in r["rows"]))
        self.assertTrue(all(x["proof"]["retouch"]=="OFF_UNQUALIFIED" for x in r["rows"]))
        self.assertEqual(r["remote_uploads"],0)
    def test_explicit_not_required_false(self):
        self.m["frames"][4]["required"]=False
        self.assertEqual(len(self.apply()["rows"]),4)
    def test_exact_parity(self):
        expected={}
        for j in validate(self.m):
            b,p,_=self.engine.render(self.src/j["original"]["leaf"],j["recipe"])
            expected[j["key"]]=p
        r=self.apply()
        for x in r["rows"]:
            p=x["proof"];self.assertEqual({k:p[k] for k in expected[x["k"]]},expected[x["k"]])
            self.assertEqual(p["output_sha"],sha((self.out/p["path"]).read_bytes()))
            self.assertNotEqual(p["source_sha"],p["source_id"])
    def test_unknown_original_and_wrong_binding(self):
        variants=[("original_id",None),("original_id","other"),("source_session_id","other")]
        for k,v in variants:
            x=copy.deepcopy(self.m);x["frames"][0]["event"][k]=v
            with self.assertRaises(Hold):validate(x)
    def test_duplicate_raw_same_preview_or_cross_session(self):
        for test in ("duplicate","preview","session"):
            a=copy.deepcopy(self.m)
            if test=="duplicate":a["frames"][1]["original"]["source_sha"]=a["frames"][0]["original"]["source_sha"]
            if test=="preview":a["frames"][1]["original"]["source_sha"]=a["frames"][1]["event"]["sha256"]
            if test=="session":a["frames"][0]["original"]["source_session_id"]="other"
            with self.assertRaises(Hold):validate(a)
    def test_selection_constraints(self):
        for bad,main in [(["mock-capture-0"]*3,"mock-capture-0"),(["mock-capture-0","mock-capture-1","unknown"],"unknown"),(["mock-capture-0","mock-capture-1","mock-capture-2"],"not-selected")]:
            a=copy.deepcopy(self.m);a["sessions"][0].update(selected=bad,main=main)
            with self.assertRaises(Hold):validate(a)
        self.m["frames"][0]["required"]=False
        with self.assertRaises(Hold):validate(self.m)
    def test_windows_alias_path_and_duplicate_leaf(self):
        for leaf in ("C:evil.dng","NUL.dng","../inside.dng","a/b.dng",self.m["frames"][1]["original"]["leaf"].lower()):
            a=copy.deepcopy(self.m);a["frames"][0]["original"]["leaf"]=leaf
            with self.assertRaises(Hold):validate(a)
    def test_duplicate_json_keys(self):
        with self.assertRaisesRegex(Hold,"DUPLICATE_JSON_KEY"):json.loads('{"a":1,"a":2}',object_pairs_hook=unique_pairs)
    def test_nonbaseline_correction_not_applied(self):
        self.m["frames"][0]["recipe"]["ev"]=1
        with self.assertRaises(Hold):validate(self.m)
    def test_source_mismatch_isolates(self):
        o=self.m["frames"][0]["original"];p=self.src/o["leaf"];p.write_bytes(b"corrupt")
        r=self.apply()
        self.assertEqual(r["rows"][0]["state"],"HOLD")
        self.assertEqual(r["rows"][0]["reason"],"SOURCE_SHA")
        self.assertEqual(sum(a["state"]=="READY" for a in r["rows"]),4)
    def test_corrupt_raw_codec_isolates(self):
        o=self.m["frames"][0]["original"];p=self.src/o["leaf"];p.write_bytes(b"broken RAW")
        o.update(source_sha=sha(p.read_bytes()),source_bytes=p.stat().st_size)
        r=self.apply()
        self.assertEqual(r["rows"][0]["reason"],"RAW_CODEC_HOLD")
        self.assertEqual(sum(a["state"]=="READY" for a in r["rows"]),4)
    def test_symlink_leaf_rejected(self):
        if os.name!="posix":self.skipTest("POSIX")
        o=self.m["frames"][0]["original"];p=self.src/o["leaf"];original=p.read_bytes()
        external=self.root/"copy.dng";external.write_bytes(original);p.unlink();p.symlink_to(external)
        r=self.apply()
        self.assertEqual(r["rows"][0]["state"],"HOLD");self.assertEqual(external.read_bytes(),original)
    def test_resume_no_rerender_and_existing_mismatch(self):
        a=self.apply();b=self.apply()
        self.assertTrue(all(x["action"]=="RECONCILED" for x in b["actions"]))
        self.assertTrue(all(x["attempts"]==1 for x in b["rows"]))
        p=self.out/b["rows"][0]["proof"]["path"];p.write_bytes(b"unrelated")
        c=self.apply();self.assertEqual(c["rows"][0]["state"],"HOLD")
        self.assertEqual(p.read_bytes(),b"unrelated")
        self.assertEqual(sum(x["state"]=="READY" for x in c["rows"]),4)
    def test_retry_source_restored_and_immutable_job(self):
        o=self.m["frames"][0]["original"];p=self.src/o["leaf"];old=p.read_bytes();p.write_bytes(b"changed")
        a=self.apply();self.assertEqual(a["rows"][0]["state"],"HOLD")
        p.write_bytes(old);b=self.apply(retry=True);self.assertEqual(b["rows"][0]["state"],"READY")
        self.assertEqual(b["rows"][0]["attempts"],2)
        self.m["frames"][0]["recipe"]["reference"]="different"
        with self.assertRaises(Hold):self.apply()
    def test_source_writes_after_ready_fail_revalidation(self):
        a=self.apply();o=self.m["frames"][0]["original"];p=self.src/o["leaf"];p.write_bytes(b"changed")
        b=self.apply();self.assertEqual(b["rows"][0]["state"],"HOLD")
        self.assertEqual((self.out/a["rows"][0]["proof"]["path"]).exists(),True)
    def test_receipt_binding_revalidate(self):
        a=self.apply();k=a["rows"][0]["k"]
        with sqlite3.connect(self.out/"queue.sqlite") as db:
            p=json.loads(db.execute("select proof from jobs where k=?",(k,)).fetchone()[0]);p["source_session_id"]="wrong-session"
            db.execute("update jobs set proof=? where k=?",(jsonb(p).decode(),k))
        b=self.apply();self.assertEqual(b["rows"][0]["reason"],"RECEIPT_BINDING_HOLD")
        self.assertEqual(sum(x["state"]=="READY" for x in b["rows"]),4)
    def test_source_mutation_during_render_no_ready(self):
        parent=self.engine;source=self.src/self.m["frames"][0]["original"]["leaf"]
        class Dirty:
            def render(self,path,recipe):
                b,p,t=parent.render(path,recipe)
                if sha(path.read_bytes())==sha(source.read_bytes()):source.write_bytes(b"mutated")
                return b,p,t
        r=Queue(self.src,self.out).run(self.m,Dirty())
        self.assertEqual(r["rows"][0]["state"],"HOLD")
        self.assertEqual(r["rows"][0]["reason"],"SOURCE_SHA")
        self.assertEqual(len(list(self.out.glob("*.jpg"))),4)
    def test_crash_after_publish_resume(self):
        manifest=self.root/"manifest.json";manifest.write_bytes(jsonb(self.m))
        cmd=[sys.executable,"-B",str(ROOT/"master.py"),str(manifest),str(self.src),str(self.out),str(UPSTREAM)]
        p=subprocess.run(cmd+["--fault-after-publish"],capture_output=True,timeout=60)
        self.assertEqual(p.returncode,77,p.stderr)
        with contextlib.closing(sqlite3.connect(self.out/"queue.sqlite")) as db:
            self.assertEqual(db.execute("select count(*) from jobs where state='READY'").fetchone()[0],0)
            self.assertEqual(db.execute("select count(*) from jobs where state='STAGED'").fetchone()[0],1)
        p=subprocess.run(cmd,capture_output=True,timeout=60)
        self.assertEqual(p.returncode,0,p.stderr)
        r=json.loads(p.stdout);self.assertTrue(all(x["attempts"]==1 for x in r["rows"]))
        self.assertEqual(sum(x["action"]=="RECONCILED" for x in r["actions"]),1)
        self.assertEqual(len(list(self.out.glob("*.jpg"))),5)
if __name__=="__main__":unittest.main(verbosity=2)
