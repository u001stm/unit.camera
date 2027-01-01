"""Independent full-frame evidence for core v1 receipt mapping; no user data."""
import json,tempfile,time,hashlib,importlib.metadata
from pathlib import Path
import jsonschema
from fixtures import fixture
from outbox import *
from mock_provider import LocalProvider
# This synthetic roster digest is real for the fixture; not a production roster.
roster={"revision_kind":"fixture-only","sessions":[{"session_id":f"session-{i}","order":"fixture-order"} for i in range(5)]}
revision=sha(canon(roster).encode())
core=json.loads(Path("core-event-v1.schema.json").read_text())
schema=json.loads(Path("contract.schema.json").read_text())
with tempfile.TemporaryDirectory() as d:
    p=Path(d);q=Outbox(p/'queue.db',clock=time.monotonic);r=LocalProvider(p/'remote.db')
    try:
        originals={}
        for i in range(100):
            m,b=fixture(i);m["roster_revision"]=revision
            jsonschema.validate(m,schema)
            q.enqueue(m,b);originals[m["destination"]]=(m,b)
        start=time.monotonic();w=Worker(q,LoopbackProvider(r.port,r.token,20))
        while w.step():pass
        wall=time.monotonic()-start
        truth=r.truth();records=[]
        for row in q.status():
            assert row["state"]=="VERIFIED"; m,b=originals[row["dest"]]
            receipt=json.loads(row["receipt"]);jsonschema.validate(receipt,core)
            assert receipt["version"]==1 and receipt["capture_id"]==m["capture_id"] and receipt["source_session_id"]==m["session_id"]
            assert receipt["source_sha"]==m["source_sha256"] and receipt["recipe"]==m["recipe_sha256"]
            assert receipt["path"]==m["destination"] and receipt["roster_revision"]==revision
            assert receipt["remote_sha"]==receipt["output_sha"]==sha(b)==truth[row["dest"]]["sha256"]
            assert receipt["bytes"]==receipt["remote_bytes"]==len(b)==truth[row["dest"]]["size"]
            assert receipt["category"]==m["category"] and receipt["account"]==m["account"]
            assert receipt["policy_revision"]==m["policy_revision"] and receipt["approval_id"]==m["approval_id"]
            assert receipt["idempotency_key"]==key_for(m)
            assert receipt["mock"] is True
            records.append({k:receipt[k] for k in ["capture_id","source_session_id","source_sha","recipe","output_sha","remote_sha",
                "bytes","remote_bytes","path","state","idempotency_key","mock","version","roster_revision","category"]})
        assert len(records)==len(truth)==len(originals)==100
        result=dict(scope="separate 100 actual localhost mock receipt schema qualification, not repeat of rate matrix",verified=100,
            exact_unique_paths=len(set(x["path"] for x in records)),exact_capture_ids=len(set(x["capture_id"] for x in records)),
            roster_fixture=roster,roster_sha256=revision,core_schema_source="ad36a842b4fb8bcad4781f11ccda072ed0d31e1d/p0/event-v1.schema.json",
            core_schema_sha256=sha(Path("core-event-v1.schema.json").read_bytes()),jsonschema=importlib.metadata.version("jsonschema"),
            wall_s=wall,records=records)
        Path("contract-results.json").write_text(json.dumps(result,indent=2)+"\n")
        print("100/100 core schema and capture/source/session/path/recipe/roster/remote-original equality; actual 20Mbit pace",round(wall,4),"s")
    finally:q.close();r.close()
