"""Independent arithmetic/contract readback of saved benchmark receipts; no network."""
import json,csv,math,hashlib
from collections import Counter
from pathlib import Path
import jsonschema
def read(n):return json.loads(Path(n).read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True)
r=read("results.json");rows=r["rows"]
assert len(rows)==24 and r["actual_yandex"] is False and r["actual_lte"] is False
assert len(set(r["output_hashes"]))==len(set(r["source_hashes"]))==100
assert Counter((x["rate_target_mbit"],x["n"]) for x in rows)==Counter({(rate,n):(3 if n==20 else 1) for rate in (1,5,10,20) for n in (1,10,20,100)})
for x in rows:
    n=x["n"];assert x["logical_bytes"]==sum(r["bytes_per_fixture"][:n])
    assert x["verified"]==x["distinct_output_sha"]==n
    assert x["puts"]==n and x["gets"]==2*n
    assert x["sent_bytes"]==x["readback_bytes"]==x["remote_received_bytes"]==x["logical_bytes"]
    assert x["wrong_session"]==x["duplicate_commits"]==x["holds"]==0
    assert x["expected_remote_root_sha"]==x["actual_remote_root_sha"]
    assert abs(x["wire_floor_upload_s"]-x["logical_bytes"]*8/(x["rate_target_mbit"]*1e6))<1e-5
    assert x["drain_wall_s"]+1e-3>=x["wire_floor_upload_s"]
    assert 0<=x["ready_to_verified_ms"]["p50"]<=x["ready_to_verified_ms"]["p95"]<=x["full_wall_s"]*1000+1
    assert x["effective_upload_mbit"]<=x["rate_target_mbit"]+0.001
c=read("contract-results.json");schema=read("core-event-v1.schema.json")
assert c["verified"]==c["exact_unique_paths"]==c["exact_capture_ids"]==100
assert len(c["records"])==100
assert c["roster_sha256"]==sha(canon(c["roster_fixture"]).encode())
for x in c["records"]:
    jsonschema.validate(x,schema)
    assert x["remote_sha"]==x["output_sha"] and x["remote_bytes"]==x["bytes"]
    assert x["idempotency_key"]==sha(canon([x[k] for k in ("source_sha","recipe","output_sha","path")]).encode())
    assert x["roster_revision"]==c["roster_sha256"]
    assert x["mock"] is True
f={x["name"]:x for x in r["failures"]}
for x in f.values():assert x["states"][-1][0]=="VERIFIED"
assert f["lost_ack"]["put_calls"]==1 and f["lost_ack"]["client_sent"]==f["lost_ack"]["fixture_bytes"]
assert f["existing_exact"]["put_calls"]==0 and f["existing_exact"]["client_sent"]==0
assert f["partial"]["provider_commits"]==1 and f["partial"]["remote_received"]==f["partial"]["fixture_bytes"]*3//2
assert f["429_then_503"]["virtual_retry_delays_s"]==[7.0,2.0]
a=r["local_selection_standin"];assert a["action_count"]==30 and a["all_actions_completed_during_pending_transfer"] and not a["errors"]
print(json.dumps({"status":"PASS saved receipt consistency; not physical test","arms":len(rows),
    "matrix_verified_events":sum(x["verified"] for x in rows),"matrix_bytes_uploaded":sum(x["sent_bytes"] for x in rows),
    "unique_fixture_corpus":100,"matched_schema_records":100,"fault_receipts":len(f),
    "selection_standin_actions_during_upload":30},sort_keys=True))
