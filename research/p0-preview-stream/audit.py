#!/usr/bin/env python3
"""Independent receipt arithmetic; does not execute transport or re-decode JPEG fixtures."""
import argparse, hashlib,json
from pathlib import Path
def sha(data):return hashlib.sha256(data).hexdigest()
def check(manifest,rows):
    by_key={o["key"]:o for o in manifest}
    assert len(by_key)==len(manifest) and len({o["sha256"] for o in manifest})==len(manifest)
    groups={};summary=[]
    for r in rows:
        n=r["n"];records=r["records"];assert len(records)==n
        ids=set();keys=set()
        for i,f in enumerate(records):
            assert f["id"]==f"F{i:04}" and f["session"]==f"S{i//20:03}" and f["generation"]==f"G{i//20:03}"
            assert f["id"] not in ids;ids.add(f["id"])
            for kind in ("preview","master"):
                k="/".join((f["session"],f["generation"],f["id"],kind));o=by_key[k]
                assert f["source_"+kind+"_sha256"]==o["sha256"];keys.add(k)
            assert f["preview_ms"]>=0 and f["master_ms"]>=0
        proof={k:{"sha256":by_key[k]["sha256"],"pixel_sha256":by_key[k]["pixel_sha256"]} for k in keys}
        digest=sha(json.dumps(proof,sort_keys=True).encode())
        assert digest==r["proof_sha256"] and r["completed"]==2*n and r["lost"]==0
        assert r["source_bytes"]==sum(by_key[k]["bytes"] for k in keys)
        assert r["preview_bytes"]==sum(by_key[k]["bytes"] for k in keys if k.endswith("/preview"))
        groups.setdefault(n,set()).add(digest)
        summary.append({"n":n,"mode":r["mode"],"rep":r["rep"],"rate_Bps":r["rate_Bps"],"matched_proof":digest,"distinct_frames":n,"verified_objects":2*n})
    assert all(len(s)==1 for s in groups.values())
    return {"scope":"independent arithmetic over existing receipt hashes/manifest (not runtime rerun or UI QA)","manifest_objects":len(manifest),"arms":len(rows),"total_frame_observations":sum(x["n"] for x in rows),"total_object_receipts":sum(x["completed"] for x in rows),"matched_groups":sorted(groups),"summary":summary}
def main():
    p=argparse.ArgumentParser();p.add_argument("manifest",type=Path);p.add_argument("results",type=Path,nargs="+");a=p.parse_args()
    rows=[]
    for f in a.results:rows+=json.loads(f.read_text())["rows"]
    print(json.dumps(check(json.loads(a.manifest.read_text()),rows),indent=2))
if __name__=="__main__":main()

