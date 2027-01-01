"""Read-only audit of the archived synthetic run. No application imports."""

import hashlib, json, sys
from pathlib import Path


def digest(s):
    return hashlib.sha256(
        json.dumps(s, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def require(ok, code):
    if not ok:
        raise ValueError(code)


def audit(d):
    require(d["production"] is False and d["delivery_authorized"] is False, "LIVE")
    roster = d["roster"].copy()
    rev = roster.pop("revision")
    require(digest(roster) == rev == d["authority"]["roster_revision"], "ROSTER")
    pairs = d["pairs"]
    ids = sorted(pairs, key=lambda k: pairs[k]["index"])
    require(
        len(ids) == 4
        and len({p["original"]["source_sha"] for p in pairs.values()}) == 4,
        "PAIRS",
    )
    expected = {ids[0], ids[2], ids[3]}
    main = ids[2]
    auth = d["authority"]
    sid = auth["sessions"][0]["id"]
    require(
        auth["selections"][0]["main"] == main
        and set(auth["selections"][0]["capture_ids"]) == expected,
        "CHOICE",
    )
    proofs = {p["capture_id"]: p for p in d["master_proofs"]}
    require(set(proofs) == set(ids) and len(proofs) == 4, "ALL_MASTERS")
    for i, cid in enumerate(ids):
        pair = pairs[cid]
        p = proofs[cid]
        t = pair["ticket"].copy()
        h = t.pop("receipt_sha256")
        c = d["color"][i]
        require(
            t["capture_id"] == cid
            and t["source_session_id"] == sid
            and h == digest(t) == c["capture_ticket_sha256"],
            "TICKET",
        )
        require(
            c["status"] == "PREVIEW_CORRECTED_CANDIDATE"
            and c["source_sha256"]
            == pair["preview_sha"]
            == p["source_id"]
            != p["source_sha"],
            "PREVIEW",
        )
        require(
            p["source_sha"] == pair["original"]["source_sha"]
            and p["output_sha"] == pair["expected_output"]
            and p["source_session_id"] == sid
            and p["recipe"] == auth["recipe_by_capture"][cid],
            "MASTER",
        )
        require(
            p["delivery_authorized"] is False
            and p["quality"] == "HOLD_UNCALIBRATED"
            and p["selected"] == (cid in expected)
            and p["main"] == (cid == main),
            "AUTHORIZATION",
        )
    objs = d["delivery"]["originals"]
    receipts = d["manifest"]["receipts"]
    require(
        len(receipts) == len(objs) == 3
        and {r["capture_id"] for r in receipts} == expected,
        "OBJECT_COUNT",
    )
    for r in receipts:
        cid = r["capture_id"]
        p = proofs[cid]
        path = f"disk:/mock-unit/fixture-order/{sid}/{cid}.jpg"
        require(
            r["path"] == path
            and r["idempotency_key"]
            == digest([p["source_sha"], p["recipe"], p["output_sha"], path]),
            "KEY",
        )
        require(
            r["mock"] is True
            and r["verified_by"] == "full_original_GET"
            and r["bytes"] == r["remote_bytes"] == objs[path]["size"] == p["bytes"]
            and r["output_sha"]
            == r["remote_sha"]
            == objs[path]["sha256"]
            == objs[path]["stored_sha256"]
            == p["output_sha"],
            "READBACK",
        )
    calls = d["delivery"]["calls"]
    require(
        sum(c["method"] == "PUT" for c in calls) == 3
        and sum(c["result"] == "drop_after_commit" for c in calls) == 1
        and "UNCERTAIN" in d["delivery"]["before_restart"],
        "RECOVERY",
    )
    draft = d["draft"]
    require(
        draft["state"] == "DRAFT_READY"
        and draft["approval_required"]
        and not draft["external_submit_allowed"]
        and not draft["raw_delete_allowed"]
        and draft["absent"] == ["absent2"],
        "DRAFT",
    )
    require(
        {r["capture_id"]: r["main"] for r in draft["draft_refs"]}
        == {k: k == main for k in expected},
        "DRAFT_CHOICE",
    )
    require(
        d["negative_cases"]["report"]["missing_revision"] == "NO_AUTHORITY",
        "NO_AUTHORITY",
    )
    print(
        "PASS · 4 pairs / 4 masters / 3 mock objects / 1 main / 1 absent / 0 live approvals"
    )


if __name__ == "__main__":
    audit(
        json.loads(
            Path(
                sys.argv[1]
                if len(sys.argv) > 1
                else Path(__file__).with_name("result.json")
            ).read_bytes()
        )
    )
