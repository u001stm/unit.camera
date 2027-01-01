"""Independent synthetic fixture/oracle tests for report gate (no photos)."""
from __future__ import annotations
import copy,json,os,sys,tempfile,subprocess,platform,statistics,time,unittest
from pathlib import Path
from hashlib import sha256
from report_gate import reconcile,Store,digest,idem,canonical,from_outbox_readback

def hashbytes(b): return sha256(b).hexdigest()

def fixture(n, seed=0):
    """n unique capture metadata records. Generate remote bytes independently;
    these tiny opaque byte stand-ins are NOT real JPEG/RAW; upstream receipts
    deliberately synthetic. Report gate only consumes reviewed receipt proofs.
    """
    assert n>=1
    order=f"mockorder-{seed}"
    shoot="mock-shoot"
    students=max(1,(n-2)//10) if n>=10 else 0
    people=[{"id":f"pupil-{i}","role":"student","status":"present","categories":["portrait"]} for i in range(students)]
    people += [{"id":"teacher-0","role":"teacher","status":"present","categories":["teacher"]},
               {"id":"absent-0","role":"student","status":"absent","categories":[]}]
    group=[{"id":"group-0","category":"class_group","members":[f"pupil-{i}" for i in range(students)]}] if students else []
    rules={"portrait":{"subject":"student","orientation":"portrait","count":3,"selection_3_1":True},
           "teacher":{"subject":"teacher","orientation":"portrait","count":1,"selection_3_1":False},
           "class_group":{"subject":"group","orientation":"landscape","count":1,"selection_3_1":False}}
    roster=dict(version=1,mock=True,order=order,shoot=shoot,start="2027-01-01T08:30:00+03:00",end="2027-01-01T12:30:00+03:00",cameras=["mock-camera"],rules=rules,people=people,groups=group)
    scope=dict(provider="mock-yandex",prefix=f"disk:/mock-unit/{order}/",account="fixture-account",policy_revision="fixture-policy-v1",approval_id="fixture-consent-v1")
    roster["destination_scope"]=scope
    roster["revision"]=digest(roster)
    r=roster["revision"]
    targets=[(f"pupil-{i}","portrait",3) for i in range(students)]
    targets.append(("teacher-0","teacher",1))
    if students: targets.append(("group-0","class_group",1))
    sessions=[]; captures=[]; selections=[]; masters=[]; receipts=[]; objects=[]; golden=[]
    budget=sum(t[2] for t in targets)
    assert n>=budget
    # Deliberately model additional captured, non-deliverable frames: no automatic publish.
    for i,(subject,cat,k) in enumerate(targets):
        sid=f"session-{i}"
        session=dict(id=sid,subject_id=subject,category=cat,order=order,shoot=shoot,roster_revision=r,confirmed=True)
        if cat=="class_group": session["members"]=group[0]["members"]
        sessions.append(session)
        ids=[]
        # distribute extras approximately evenly over pupil sessions; teacher-only 1/2 etc.
        extras=(n-budget)//max(1,students) if i<students else 0
        if i==0: extras+=(n-budget)%max(1,students) if students else n-budget
        for j in range(k+extras):
            cid=f"capture-{len(captures)}"
            token=f"{seed}/{cid}/source"
            c=dict(version=1,capture_id=cid,source_session_id=sid,source_sha=hashbytes(token.encode()),source_binding_verified=True,
                   generation="generation-1",camera="mock-camera",capture_time="2027-01-01T09:00:00+03:00")
            captures.append(c)
            if j>=k: continue
            ids.append(cid)
            # Mock local and remote receipts computed from immutable copied payload, not from receipt strings.
            payload=f"synthetic-{seed}/{cid}/verified-master".encode()
            remote=bytes(bytearray(payload))
            out=hashbytes(payload); recipe=hashbytes(b"frozen-mock-recipe")
            path=f"disk:/mock-unit/{order}/{sid}/{cid}.jpg"
            dims=[5000,3333] if cat=="class_group" else [3333,5000]
            masters.append(dict(version=1,mock=True,capture_id=cid,source_session_id=sid,source_sha=c["source_sha"],
                                output_sha=out,recipe=recipe,pixel_sha=hashbytes(f"{seed}/{cid}/pixels".encode()),icc_sha=hashbytes(b"mock-srgb"),
                                roster_revision=r,state="VERIFIED",quality_state="VERIFIED",bytes=len(payload),dimensions=dims,orientation=1,
                                source_verified=True,capture_metadata_verified=True,full_decode_verified=True))
            receipts.append(dict(version=1,mock=True,capture_id=cid,source_session_id=sid,source_sha=c["source_sha"],
                                 output_sha=out,remote_sha=hashbytes(remote),bytes=len(payload),remote_bytes=len(remote),recipe=recipe,path=path,
                                 state="VERIFIED",category=cat,roster_revision=r,account=scope["account"],policy_revision=scope["policy_revision"],approval_id=scope["approval_id"],idempotency_key=hashbytes(json.dumps([c["source_sha"],recipe,out,path],separators=(",",":")).encode())))
            objects.append(dict(path=path,state="VERIFIED",sha=hashbytes(remote),bytes=len(remote),account=scope["account"],policy_revision=scope["policy_revision"],approval_id=scope["approval_id"]))
            # Independent expected oracle from declared target categories and producer index, not reconcile().
            golden.append((cid,sid,subject,cat,j==0 and cat=="portrait",path,out,len(payload),recipe,c["source_sha"],r))
        selections.append(dict(source_session_id=sid,capture_ids=ids,main=ids[0] if cat=="portrait" else None,
                               confirmed=True,roster_revision=r))
    assert len(captures)==n
    manifest=dict(version=1,mock=True,order=order,shoot=shoot,roster_revision=r,sessions=sessions,captures=captures,selections=selections,
                  masters=masters,receipts=receipts)
    authority=dict(version=1,mock=True,order=order,roster_revision=r,source="mock-core-db-v1",
                   sessions=copy.deepcopy(sessions),captures=copy.deepcopy(captures),selections=copy.deepcopy(selections),
                   destination_scope=copy.deepcopy(scope),recipe_by_capture={m["capture_id"]:m["recipe"] for m in masters})
    observed={o["path"]:dict(sha256=o["sha"],stored_sha256=o["sha"],size=o["bytes"]) for o in objects}
    remote_truth=from_outbox_readback(order,copy.deepcopy(scope),observed)
    return dict(roster=roster,manifest=manifest,authority=authority,remote_truth=remote_truth), set(golden)

def gate(p,rev=None):
    return reconcile(p["roster"],rev or p["roster"]["revision"],p["manifest"],p["remote_truth"],p["authority"])

def actual(result):
    return {tuple(x[k] for k in ["capture_id","source_session_id","subject_id","category","main","path","output_sha","bytes","recipe","source_sha","roster_revision"]) for x in result["draft_refs"]}

def good(p,g):
    r=gate(p)
    assert r["state"]=="DRAFT_READY",r
    assert actual(r)==g and r["counts"]["required_cells"]==len(g)==r["counts"]["covered_cells"]
    assert r["counts"]["exception_count"]==0 and not r["external_submit_allowed"] and r["approval_required"]
    assert not r["raw_delete_allowed"] and r["human_postprocess_seconds"] is None
    assert r["absent"]==["absent-0"]
    return r

def modify(p,f):
    m=p["manifest"]; r=p["roster"]; t=p["remote_truth"]; a=p["authority"]
    if f=="wrong_association": m["captures"][0]["source_session_id"]=m["sessions"][-1]["id"]
    elif f=="coordinated_wrong_association": # swap both trusted-looking manifest session subjects, not independent truth
        m["sessions"][0]["subject_id"]="unknown-person"
    elif f=="duplicate_capture": m["captures"].append(copy.deepcopy(m["captures"][0]))
    elif f=="duplicate_source": m["captures"][1]["source_sha"]=m["captures"][0]["source_sha"]
    elif f=="three_not_distinct": m["selections"][0]["capture_ids"]=[m["selections"][0]["capture_ids"][0]]*3
    elif f=="main_foreign": m["selections"][0]["main"]=m["captures"][-1]["capture_id"]
    elif f=="stale_roster": m["roster_revision"]="a"*64
    elif f=="missing_group": 
        sid=m["sessions"][-1]["id"]; m["selections"]=[x for x in m["selections"] if x["source_session_id"]!=sid]
    elif f=="portrait_landscape": m["masters"][0]["dimensions"]=[5000,3333]
    elif f=="group_vertical": m["masters"][-1]["dimensions"]=[3333,5000]
    elif f=="group_membership": m["sessions"][-1]["members"]=["absent-0"]
    elif f=="absent_capture": m["sessions"][0]["subject_id"]="absent-0"
    elif f=="consent_denied":
        r["people"][0]["status"]="consent_denied"; r["people"][0]["categories"]=[]
        r["revision"]=digest({k:v for k,v in r.items() if k!="revision"})
        m["roster_revision"]=a["roster_revision"]=r["revision"]
    elif f=="upload_incomplete": m["receipts"].pop(0)
    elif f=="receipt_wrong_hash": m["receipts"][0]["remote_sha"]="b"*64
    elif f=="remote_readback_changed": t["objects"][0]["sha"]="b"*64
    elif f=="remote_size_changed": t["objects"][0]["bytes"]+=1
    elif f=="remote_extra": t["objects"].append(dict(path=f"disk:/mock-unit/{r['order']}/extra.jpg",state="VERIFIED",sha="a"*64,bytes=1))
    elif f=="unselected_upload":
        row=copy.deepcopy(m["receipts"][0]); row["capture_id"]="unselected-x"; m["receipts"].append(row)
    elif f=="unverified_master": m["masters"][0]["quality_state"]="HOLD"
    elif f=="wrong_generation": m["captures"][0]["generation"]="old-generation"
    elif f=="unknown_time": m["captures"][0]["capture_time"]=None
    elif f=="camera_clock_wrong": 
        m["captures"][0]["capture_time"]="2027-01-01T12:30:00+03:00"; a["captures"][0]["capture_time"]=m["captures"][0]["capture_time"]
    elif f=="idempotency_key_changed": m["receipts"][0]["idempotency_key"]="a"*64
    elif f=="foreign_dest": m["receipts"][0]["path"]="disk:/mock-unit/other-order/file.jpg"
    elif f=="duplicate_destination": m["receipts"][1]["path"]=m["receipts"][0]["path"]
    elif f=="duplicate_output": m["masters"][1]["output_sha"]=m["masters"][0]["output_sha"]
    elif f=="stale_selection": m["selections"][0]["roster_revision"]="a"*64
    elif f=="missing_offset": m["captures"][0]["capture_time"]="2027-01-01T09:00:00"
    elif f=="not_mock": m["mock"]=False
    elif f=="malformed": m["masters"][0]["bytes"]=[]
    elif f=="master_source_swapped": m["masters"][0]["source_sha"]=m["masters"][1]["source_sha"]
    elif f=="malformed_claim": m["receipts"][0]["remote_bytes"]=True
    elif f=="authority_missing": a["captures"].pop(0)
    elif f=="foreign_policy": m["receipts"][0]["policy_revision"]="a"*64
    elif f=="remote_foreign_account": t["objects"][0]["account"]="foreign"
    elif f=="wrong_approved_recipe": m["masters"][0]["recipe"]="a"*64
    elif f=="stale_receipt_roster": m["receipts"][0]["roster_revision"]="a"*64
    else: raise AssertionError(f)

FAULTS=[
("wrong_association","CAPTURE_AUTHORITY_MISMATCH"),
("coordinated_wrong_association","SESSION_AUTHORITY_MISMATCH"),
("duplicate_capture","CAPTURE_DUPLICATE"),
("duplicate_source","CAPTURE_SOURCE_DUPLICATE_OR_INVALID"),
("three_not_distinct","SELECTION_COUNT_OR_ASSOCIATION"),
("main_foreign","SELECTION_MAIN_MISSING_OR_FOREIGN"),
("stale_roster","ROSTER_REVISION_STALE_OR_UNVERIFIED"),
("missing_group","REQUIRED_CELL_SELECTION_MISSING"),
("portrait_landscape","CATEGORY_ORIENTATION_MISMATCH"),
("group_vertical","CATEGORY_ORIENTATION_MISMATCH"),
("group_membership","GROUP_MEMBERSHIP_MISMATCH"),
("absent_capture","SESSION_ASSOCIATION_UNVERIFIED"),
("consent_denied","CONSENT_DENIED"),
("upload_incomplete","REMOTE_RECEIPT_MISSING"),
("receipt_wrong_hash","REMOTE_RECEIPT_MISMATCH"),
("remote_readback_changed","REMOTE_READBACK_MISSING_OR_MISMATCH"),
("remote_size_changed","REMOTE_READBACK_MISSING_OR_MISMATCH"),
("remote_extra","UNREFERENCED_REMOTE_OBJECT"),
("unselected_upload","UNSELECTED_MASTER_OR_UPLOAD"),
("unverified_master","MASTER_RECEIPT_UNVERIFIED_OR_MISMATCH"),
("wrong_generation","CAPTURE_AUTHORITY_MISMATCH"),
("unknown_time","CAPTURE_TIME_CAMERA_UNVERIFIED"),
("camera_clock_wrong","CAPTURE_OUTSIDE_SHOOT"),
("idempotency_key_changed","REMOTE_RECEIPT_MISMATCH"),
("foreign_dest","DESTINATION_SCOPE_INVALID"),
("duplicate_destination","DUPLICATE_DESTINATION"),
("duplicate_output","DUPLICATE_OUTPUT_SHA"),
("stale_selection","SELECTION_NOT_CONFIRMED_OR_STALE"),
("missing_offset","CAPTURE_TIME_CAMERA_UNVERIFIED"),
("not_mock","INVALID_VERSION_OR_SCOPE"),
("malformed","MASTER_RECEIPT_UNVERIFIED_OR_MISMATCH"),
("master_source_swapped","MASTER_RECEIPT_UNVERIFIED_OR_MISMATCH"),
("malformed_claim","REMOTE_RECEIPT_MISMATCH"),
("authority_missing","CAPTURE_AUTHORITY_MISMATCH"),
("foreign_policy","REMOTE_RECEIPT_MISMATCH"),
("remote_foreign_account","REMOTE_READBACK_MISSING_OR_MISMATCH"),
("wrong_approved_recipe","MASTER_RECEIPT_UNVERIFIED_OR_MISMATCH"),
("stale_receipt_roster","REMOTE_RECEIPT_MISMATCH")
]
def bad(p,f,expected):
    modify(p,f); r=gate(p); codes={e["code"] for e in r["errors"]}
    assert r["state"]=="HOLD" and r["draft_refs"]==[] and not r["external_submit_allowed"] and expected in codes,(f,expected,codes)
    return r

class Test(unittest.TestCase):
    def test_sizes_and_independent_oracle(self):
        for n in [1,10,20,100,600,1000]:
            p,g=fixture(n,n); good(p,g)
    def test_faults(self):
        for f,e in FAULTS:
            with self.subTest(f=f): bad(fixture(100,17)[0],f,e)
    def test_single_pupil_incomplete(self):
        p,g=fixture(10); p["manifest"]["selections"][0]["capture_ids"]=p["manifest"]["selections"][0]["capture_ids"][:1]
        p["authority"]["selections"]=copy.deepcopy(p["manifest"]["selections"])
        r=gate(p); self.assertEqual(r["state"],"HOLD"); self.assertIn("SELECTION_COUNT_OR_ASSOCIATION",{x["code"] for x in r["errors"]})
    def test_explicit_independent_revision(self):
        p,g=fixture(10); self.assertEqual(gate(p,"1"*64)["state"],"HOLD")
    def test_order_arbitrary(self):
        p,g=fixture(100); p["manifest"]["captures"].reverse(); p["manifest"]["masters"].reverse(); p["manifest"]["receipts"].reverse()
        p["manifest"]["sessions"].reverse(); good(p,g)
    def test_exception_then_reconcile(self):
        p,g=fixture(10)
        with tempfile.TemporaryDirectory() as d:
            st=Store(Path(d)/"draft.db")
            try:
                st.set_revision(p["roster"]["order"], p["roster"]["revision"])
                fault=copy.deepcopy(p); modify(fault,"upload_incomplete")
                r=st.prepare(fault["roster"],fault["manifest"],fault["remote_truth"],fault["authority"])
                self.assertEqual(r["state"],"HOLD"); self.assertEqual(st.load(p["roster"]["order"])["draft_refs"],[])
                r=st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"])
                self.assertEqual(actual(r),g)
                self.assertEqual(st.load(p["roster"]["order"]),r)
            finally: st.close()
    def test_crash_before_commit_and_restart(self):
        p,g=fixture(20); order=p["roster"]["order"]; rev=p["roster"]["revision"]
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"draft.db"
            st=Store(db); st.set_revision(order,rev)
            original=st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"]); st.close()
            # Child writes a different HOLD report but dies before transaction commit.
            cmd=[sys.executable,"-B",str(Path(__file__).resolve()),"--crash",str(db)]
            proc=subprocess.run(cmd,capture_output=True,timeout=20)
            self.assertEqual(proc.returncode,73,proc.stderr.decode())
            st=Store(db)
            try:
                self.assertEqual(st.load(order),original)
                modified=copy.deepcopy(p); modify(modified,"upload_incomplete")
                self.assertEqual(st.prepare(modified["roster"],modified["manifest"],modified["remote_truth"],modified["authority"])["state"],"HOLD")
                self.assertEqual(st.load(order)["draft_refs"],[])
                self.assertEqual(st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"]),original)
            finally: st.close()
    def test_authority_update_cas(self):
        p,g=fixture(10); order=p["roster"]["order"]; rev=p["roster"]["revision"]
        with tempfile.TemporaryDirectory() as d:
            st=Store(Path(d)/"draft.db"); st.set_revision(order,rev)
            st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"])
            new="f"*64
            with self.assertRaisesRegex(ValueError,"STALE_AUTHORITY"): st.set_revision(order,new)
            st.set_revision(order,new,previous=rev)
            self.assertIsNone(st.load(order))
            self.assertEqual(st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"])["state"],"HOLD")
            self.assertIsNone(st.load(order))
            st.close()
    def test_partial_tx_exception(self):
        p,g=fixture(10); order=p["roster"]["order"]; rev=p["roster"]["revision"]
        with tempfile.TemporaryDirectory() as d:
            st=Store(Path(d)/"draft.db"); st.set_revision(order,rev)
            before=st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"])
            modify(p,"upload_incomplete")
            def bomb(): raise RuntimeError("injection")
            with self.assertRaises(RuntimeError): st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"],inject=bomb)
            self.assertEqual(st.load(order),before)
            st.close()
    def test_forged_valid_receipt_not_readback(self):
        p,g=fixture(10); old=p["manifest"]["masters"][0]; r=p["manifest"]["receipts"][0]
        old["output_sha"]="1"*64
        r["output_sha"]=r["remote_sha"]=old["output_sha"]
        r["idempotency_key"]=idem(r["source_sha"],r["recipe"],r["output_sha"],r["path"])
        result=gate(p); self.assertIn("REMOTE_READBACK_MISSING_OR_MISMATCH",{a["code"] for a in result["errors"]})
        self.assertEqual(result["draft_refs"],[])
    def test_cli_clean_and_hold(self):
        p,g=fixture(10,321)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); ip=root/"input.json"; db=root/"draft.db"
            cmd=[sys.executable,"-B",str(Path(__file__).with_name("report_gate.py")),"--input",str(ip),"--revision",p["roster"]["revision"],"--db",str(db)]
            ip.write_text(json.dumps(p))
            good_run=subprocess.run(cmd,capture_output=True,timeout=20)
            self.assertEqual(good_run.returncode,0,good_run.stderr.decode())
            self.assertEqual(actual(json.loads(good_run.stdout)),g)
            modify(p,"upload_incomplete"); ip.write_text(json.dumps(p))
            hold_run=subprocess.run(cmd,capture_output=True,timeout=20)
            self.assertEqual(hold_run.returncode,2,hold_run.stderr.decode())
            report=json.loads(hold_run.stdout); self.assertEqual(report["state"],"HOLD"); self.assertEqual(report["draft_refs"],[])
    def test_outbox_readback_adapter(self):
        p,g=fixture(10); scope=p["roster"]["destination_scope"]; order=p["roster"]["order"]
        observed={o["path"]:dict(sha256=o["sha"],stored_sha256=o["sha"],size=o["bytes"]) for o in p["remote_truth"]["objects"]}
        p["remote_truth"]=from_outbox_readback(order,scope,observed); good(p,g)
        first=next(iter(observed)); observed[first]["stored_sha256"]="a"*64
        with self.assertRaisesRegex(ValueError,"READBACK_PARITY"): from_outbox_readback(order,scope,observed)
        with self.assertRaisesRegex(ValueError,"READBACK_SCOPE"): from_outbox_readback("foreign",scope,observed)
    def test_missing_authority(self):
        p,g=fixture(10); p["authority"]={}
        self.assertEqual(gate(p)["state"],"HOLD")

def percentile(v,p):
    # nearest-rank empirical percentile, no claims about real hardware.
    import math
    return sorted(v)[max(0, math.ceil(len(v)*p)-1)]

def benchmark():
    result=[]
    for n in [1,10,20,100,600,1000]:
        cases=[fixture(n,i+100+n) for i in range(5)]
        times=[]; durable=[]; oracle=0; total=0; pairs=[]
        for p,g in cases:
            s=time.perf_counter_ns(); r=gate(p); times.append((time.perf_counter_ns()-s)/1e6)
            assert actual(r)==g and r["state"]=="DRAFT_READY"
            oracle+=len(g); total+=len(p["manifest"]["captures"])
            with tempfile.TemporaryDirectory() as d:
                st=Store(Path(d)/"draft.db"); st.set_revision(p["roster"]["order"], p["roster"]["revision"])
                s=time.perf_counter_ns(); q=st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"]); durable.append((time.perf_counter_ns()-s)/1e6)
                assert q==r
                pairs.append(dict(order=p["roster"]["order"],roster_revision=p["roster"]["revision"],manifest_digest=r["manifest_digest"],read_only_report_sha=digest(r),durable_report_sha=digest(q),independent_expected_refs_digest=digest(sorted(g)),actual_refs_digest=digest(sorted(actual(r))),required_refs=len(g),captured=n,exact=True))
                st.close()
        result.append(dict(capture_count=n,unique_capture_records_across_runs=total,run_count=5,expected_refs_per_run=len(cases[0][1]),oracle_refs_exact=oracle,
                           validator_ms=times,validator_p50_ms=statistics.median(times),validator_p95_ms=percentile(times,.95),
                           sqlite_full_commit_ms=durable,sqlite_full_commit_p50_ms=statistics.median(durable),sqlite_full_commit_p95_ms=percentile(durable,.95),
                           exceptions_clean=0,matched_pairs=pairs))
    fails=[]
    for seed in [1,2,3]:
        for f,e in FAULTS:
            r=bad(fixture(100,seed)[0],f,e)
            fails.append(dict(seed=seed,fault=f,expected=e,held=r["state"]=="HOLD",draft_count=len(r["draft_refs"])))
    return dict(version=1,scope="synthetic metadata-only; independent opaque mock remote payload readback, no actual JPEG/RAW or identity",runtime=platform.python_version(),
                platform=platform.platform(),co_load="shared cloud CPU; serial process nice 15; no hardware/mobile/LTE measurements",
                matched_baseline="read-only reconcile; candidate same reconcile plus WAL FULL durable commit; old UNIT.LAB JPEG decode gate not comparable",
                timing_boundary="reconcile only; separate SQLite WAL FULL prepare transaction; fixture creation, external truth generation, setup and reopen excluded",
                runs=result,faults=fails,faults_held=len(fails),human_postprocess_seconds=None,external_submit_allowed=False,native_portal="HOLD")

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--crash":
        p,g=fixture(20); modify(p,"upload_incomplete")
        st=Store(sys.argv[2]); st.prepare(p["roster"],p["manifest"],p["remote_truth"],p["authority"],inject=lambda:os._exit(73))
        raise SystemExit(2)
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Test)
    report=unittest.TextTestRunner(verbosity=2).run(suite)
    if not report.wasSuccessful(): raise SystemExit(1)
    if "--bench" in sys.argv:
        print(json.dumps({"unit_tests_passed":report.testsRun,**benchmark()},indent=2))
