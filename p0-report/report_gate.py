"""UNIT.CAMERA school-live report gate, v1. Offline mock only.

Roster/selection/capture/master and provider read-back are distinct trusted local
inputs. No camera, face inference, customer data, network, send or delete.
"""
from __future__ import annotations
import hashlib, json, re, sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from datetime import datetime, timezone

VERSION=1
SHA=re.compile(r"[0-9a-f]{64}\Z")
ID=re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}\Z")
PATH=re.compile(r"disk:/mock-unit/[a-zA-Z0-9_-]+/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+[.]jpg\Z")

# Identical canonical digest semantics to UNIT.LAB school_qa canonical_digest
# at 00d520a; image/decode proof stays upstream rather than being repeated here.
def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(",",":"), ensure_ascii=True, allow_nan=False)
def digest(o):
    return hashlib.sha256(canonical(o).encode()).hexdigest()
def isid(x):
    return isinstance(x,str) and bool(ID.fullmatch(x))
def issha(x):
    return isinstance(x,str) and bool(SHA.fullmatch(x))
def positive(x):
    return type(x) is int and x>0
def shape(v):
    return isinstance(v,list) and len(v)==2 and all(positive(x) for x in v)
def direction(v):
    return "portrait" if v[0]<v[1] else "landscape" if v[0]>v[1] else "square"
def aware(v):
    if not isinstance(v,str): return False
    try:
        dt=datetime.fromisoformat(v)
        return dt.tzinfo is not None and dt.utcoffset() is not None
    except (ValueError,TypeError,OverflowError): return False
def utc(v):
    return datetime.fromisoformat(v).astimezone(timezone.utc)
def unique(items):
    return all(isid(x) for x in items) and len(set(items))==len(items)
def idem(s, recipe, output, dest):
    # This adapter calculates its own deterministic binding. Other producer
    # idempotency recipes need an explicitly versioned converter; do not guess.
    return digest([s,recipe,output,dest])

def from_outbox_readback(order, trusted_scope, observed):
    """Map independently collected LTE mock readback dictionary to v1 truth.

    Scope must come from trusted provider configuration/authority, not from a
    receipt or untrusted client. Refuse mismatched stored/computed SHA or scope.
    The caller must independently obtain this map after full original GET.
    This does not authenticate the provider or turn an upload receipt into truth.
    """
    if (not isid(order) or not isinstance(trusted_scope,dict) or trusted_scope.get("provider")!="mock-yandex"
        or trusted_scope.get("prefix")!=f"disk:/mock-unit/{order}/" or any(not isid(trusted_scope.get(k)) for k in ("account","policy_revision","approval_id"))
        or not isinstance(observed,dict)):
        raise ValueError("READBACK_SCOPE")
    objects=[]
    for path,v in sorted(observed.items()):
        if (not isinstance(path,str) or not PATH.fullmatch(path) or not path.startswith(trusted_scope["prefix"])
            or not isinstance(v,dict) or not issha(v.get("sha256")) or v.get("stored_sha256")!=v.get("sha256") or not positive(v.get("size"))):
            raise ValueError("READBACK_PARITY")
        objects.append({"path":path,"bytes":v["size"],"sha":v["sha256"],"state":"VERIFIED",
                        **{k:trusted_scope[k] for k in ("account","policy_revision","approval_id")}})
    return {"version":VERSION,"mock":True,"order":order,"destination_scope":trusted_scope,"objects":objects}

def reconcile(roster, expected_revision, manifest, remote_truth, authority):
    """Return fail-closed draft only after independent mock remote parity.
    Inputs must come from read-only trusted adapters, not kiosk/client payloads.
    Hashes here bind evidence, not authenticate the source or prove visual QA.
    """
    errs=[]; verified=[]; covered=Counter(); absent=[]; required=0; selected=set()
    def err(code, pointer=None): errs.append({"code":code,"ref":pointer})
    def index(rows, field, duplicate_code):
        out={}
        if not isinstance(rows,list): raise ValueError("rows")
        for row in rows:
            k=row.get(field)
            if not isid(k) or k in out:
                err(duplicate_code,k if isid(k) else None)
            else: out[k]=row
        return out
    def result(state):
        return {"version":VERSION,"state":state,"scope":"SYNTHETIC_MOCK_ONLY",
                "manifest_digest":digest(manifest),"roster_revision":roster.get("revision"),
                "counts":{"required_cells":required,"covered_cells":sum(covered.values()),
                          "verified_capture_refs":len(verified),"exception_count":len(errs)},
                "absent":absent, "errors":errs,
                "draft_refs":verified if state=="DRAFT_READY" else [],
                "approval_required":True,"external_submit_allowed":False,
                "raw_delete_allowed":False,"human_postprocess_seconds":None}
    try:
        if any(type(x.get("version")) is not int or x["version"]!=VERSION or x.get("mock") is not True for x in (roster,manifest,remote_truth,authority)):
            err("INVALID_VERSION_OR_SCOPE"); return result("HOLD")
        rid=roster["revision"]
        identity=digest({k:v for k,v in roster.items() if k!="revision"})
        if not issha(rid) or rid!=identity or rid!=expected_revision or manifest.get("roster_revision")!=rid:
            err("ROSTER_REVISION_STALE_OR_UNVERIFIED"); return result("HOLD")
        order=roster["order"]; shoot=roster["shoot"]; start=roster["start"]; end=roster["end"]
        cameras=roster["cameras"]
        if not (isid(order) and isid(shoot) and aware(start) and aware(end) and utc(start)<utc(end) and isinstance(cameras,list) and cameras and unique(cameras)):
            err("ROSTER_SCOPE_INVALID"); return result("HOLD")
        scope=roster["destination_scope"]
        if (scope.get("provider")!="mock-yandex" or scope.get("prefix")!=f"disk:/mock-unit/{order}/" or not isid(scope.get("account")) or not isid(scope.get("policy_revision")) or not isid(scope.get("approval_id"))
            or remote_truth.get("destination_scope")!=scope or authority.get("destination_scope")!=scope):
            err("DESTINATION_AUTHORITY_MISMATCH"); return result("HOLD")
        if (manifest.get("order")!=order or manifest.get("shoot")!=shoot or remote_truth.get("order")!=order or authority.get("order")!=order
                or authority.get("roster_revision")!=rid or authority.get("source")!="mock-core-db-v1"):
            err("ORDER_OR_SHOOT_MISMATCH"); return result("HOLD")
        rules=roster["rules"]
        if not isinstance(rules,dict) or not rules: raise ValueError("rules")
        for kind, rule in rules.items():
            if (not isid(kind) or not isinstance(rule,dict) or rule.get("subject") not in ["student","teacher","group"]
                or not positive(rule.get("count")) or rule.get("orientation") not in ["portrait","landscape","any"]
                or type(rule.get("selection_3_1")) is not bool
                or (rule["selection_3_1"] and (rule["count"]!=3 or rule["subject"]!="student"))):
                err("CATEGORY_RULE_INVALID",kind)
        people=index(roster["people"],"id","DUPLICATE_OR_INVALID_ROSTER_ID")
        groups=index(roster["groups"],"id","DUPLICATE_OR_INVALID_GROUP_ID")
        if set(people)&set(groups): err("ROSTER_ID_NAMESPACE_COLLISION")
        targets={}
        for k,p in people.items():
            status=p.get("status"); role=p.get("role"); cats=p.get("categories")
            if role not in ["student","teacher"] or status not in ["present","absent","consent_denied"] or not isinstance(cats,list) or not unique(cats):
                err("PERSON_RULE_INVALID",k); continue
            if status=="absent":
                absent.append(k)
                if cats: err("ABSENT_HAS_REQUIRED_CATEGORY",k)
                continue
            if status=="consent_denied":
                err("CONSENT_DENIED",k)
                if cats: err("DENIED_HAS_REQUIRED_CATEGORY",k)
                continue
            if not cats:
                err("PRESENT_WITHOUT_CATEGORY",k); continue
            for cat in cats:
                rule=rules.get(cat)
                if not rule or rule.get("subject")!=role:
                    err("PERSON_CATEGORY_MISMATCH",k); continue
                targets[(k,cat)]=rule
        for k,g in groups.items():
            cat=g.get("category"); members=g.get("members")
            rule=rules.get(cat)
            if (not rule or rule.get("subject")!="group" or not isinstance(members,list) or not members
                or not unique(members) or any(people.get(i,{}).get("status")!="present" for i in members)):
                err("GROUP_MEMBERS_OR_CATEGORY_INVALID",k); continue
            targets[(k,cat)]=rule
        if not targets:
            err("NO_REQUIRED_CELLS")
        required=sum(r["count"] for r in targets.values())
        if errs: return result("HOLD")

        sessions=index(manifest["sessions"],"id","SESSION_DUPLICATE")
        authority_sessions=index(authority["sessions"],"id","AUTHORITY_SESSION_DUPLICATE")
        if sessions!=authority_sessions: err("SESSION_AUTHORITY_MISMATCH")
        session_cells={}
        for sid,s in sessions.items():
            cell=(s.get("subject_id"),s.get("category"))
            if cell not in targets or s.get("order")!=order or s.get("shoot")!=shoot or s.get("roster_revision")!=rid or s.get("confirmed") is not True:
                err("SESSION_ASSOCIATION_UNVERIFIED",sid); continue
            if cell in session_cells: err("CELL_HAS_MULTIPLE_SESSIONS",sid)
            else: session_cells[cell]=sid
            if cell[0] in groups and s.get("members")!=groups[cell[0]]["members"]:
                err("GROUP_MEMBERSHIP_MISMATCH",sid)
        captures=index(manifest["captures"],"capture_id","CAPTURE_DUPLICATE")
        authority_captures=index(authority["captures"],"capture_id","AUTHORITY_CAPTURE_DUPLICATE")
        if captures!=authority_captures: err("CAPTURE_AUTHORITY_MISMATCH")
        sources=set(); frames_by_session=defaultdict(set)
        bad_capture=set()
        for cid,c in captures.items():
            sid=c.get("source_session_id")
            bad=len(errs)
            if sid not in sessions or type(c.get("version")) is not int or c.get("version")!=VERSION or c.get("source_binding_verified") is not True:
                err("CAPTURE_SESSION_OR_SOURCE_UNVERIFIED",cid)
            if c.get("source_sha") in sources or not issha(c.get("source_sha")):
                err("CAPTURE_SOURCE_DUPLICATE_OR_INVALID",cid)
            else: sources.add(c["source_sha"])
            if not isid(c.get("generation")) or c.get("camera") not in cameras or not aware(c.get("capture_time")):
                err("CAPTURE_TIME_CAMERA_UNVERIFIED",cid)
            elif not (utc(start)<=utc(c["capture_time"])<utc(end)):
                err("CAPTURE_OUTSIDE_SHOOT",cid)
            if len(errs)>bad: bad_capture.add(cid)
            else: frames_by_session[sid].add(cid)
        choices=index(manifest["selections"],"source_session_id","SELECTION_DUPLICATE")
        authority_choices=index(authority["selections"],"source_session_id","AUTHORITY_SELECTION_DUPLICATE")
        if choices!=authority_choices: err("SELECTION_AUTHORITY_MISMATCH")
        explicit=set()
        for sid, choice in choices.items():
            s=sessions.get(sid); ids=choice.get("capture_ids"); main=choice.get("main")
            if not s: err("SELECTION_UNKNOWN_SESSION",sid); continue
            rule=targets.get((s.get("subject_id"),s.get("category")))
            if not rule or not isinstance(ids,list) or not unique(ids) or len(ids)!=rule["count"] or not set(ids)<=frames_by_session[sid]:
                err("SELECTION_COUNT_OR_ASSOCIATION",sid); continue
            if rule["selection_3_1"] and main not in ids:
                err("SELECTION_MAIN_MISSING_OR_FOREIGN",sid); continue
            if not rule["selection_3_1"] and main is not None:
                err("MAIN_NOT_APPLICABLE",sid); continue
            if choice.get("confirmed") is not True or choice.get("roster_revision")!=rid:
                err("SELECTION_NOT_CONFIRMED_OR_STALE",sid); continue
            explicit.update(ids)
        for cell,r in targets.items():
            sid=session_cells.get(cell)
            if sid not in choices:
                err("REQUIRED_CELL_SELECTION_MISSING",sid or cell[0])
        selected=explicit

        master=index(manifest["masters"],"capture_id","DUPLICATE_MASTER")
        receipts=index(manifest["receipts"],"capture_id","DUPLICATE_REMOTE_RECEIPT")
        objects={}
        if not isinstance(remote_truth["objects"],list): raise ValueError("objects")
        for x in remote_truth["objects"]:
            path=x.get("path")
            if not isinstance(path,str) or not PATH.fullmatch(path) or path in objects:
                err("REMOTE_PATH_DUPLICATE_OR_INVALID")
            else: objects[path]=x
        output_shas=set(); object_paths=set(); keys=set()
        # Do not accept missing rows or extra delivered files for an unselected source.
        for cid in sorted(set(master)|set(receipts)):
            if cid not in selected: err("UNSELECTED_MASTER_OR_UPLOAD",cid)
        for cid in sorted(selected):
            c=captures.get(cid); m=master.get(cid); r=receipts.get(cid)
            if cid in bad_capture or c is None: continue
            if not m: err("MASTER_MISSING",cid); continue
            if not r: err("REMOTE_RECEIPT_MISSING",cid); continue
            sid=c["source_session_id"]; sess=sessions[sid]; cell=(sess["subject_id"],sess["category"]); rule=targets[cell]
            before=len(errs)
            if (type(m.get("version")) is not int or m.get("version")!=VERSION or m.get("state")!="VERIFIED" or m.get("quality_state")!="VERIFIED" or m.get("mock") is not True
                or m.get("source_session_id")!=sid or m.get("source_sha")!=c["source_sha"] or m.get("roster_revision")!=rid
                or not issha(m.get("output_sha")) or not issha(m.get("recipe")) or not issha(m.get("pixel_sha")) or not issha(m.get("icc_sha"))
                or m.get("recipe")!=authority["recipe_by_capture"].get(cid)
                or not positive(m.get("bytes")) or not shape(m.get("dimensions")) or type(m.get("orientation")) is not int or m.get("orientation")!=1
                or m.get("source_verified") is not True or m.get("capture_metadata_verified") is not True
                or m.get("full_decode_verified") is not True):
                err("MASTER_RECEIPT_UNVERIFIED_OR_MISMATCH",cid)
            elif rule["orientation"]!="any" and direction(m["dimensions"])!=rule["orientation"]:
                err("CATEGORY_ORIENTATION_MISMATCH",cid)
            out=m.get("output_sha"); path=r.get("path"); key=r.get("idempotency_key")
            if issha(out):
                if out in output_shas: err("DUPLICATE_OUTPUT_SHA",cid)
                output_shas.add(out)
            prefix=scope["prefix"]
            if not isinstance(path,str) or not PATH.fullmatch(path) or not path.startswith(prefix):
                err("DESTINATION_SCOPE_INVALID",cid)
            else:
                if path in object_paths: err("DUPLICATE_DESTINATION",cid)
                object_paths.add(path)
            if (type(r.get("version")) is not int or r.get("version")!=VERSION or r.get("state")!="VERIFIED" or r.get("mock") is not True
                or r.get("source_session_id")!=sid or r.get("source_sha")!=c["source_sha"]
                or r.get("category")!=cell[1] or r.get("roster_revision")!=rid
                or any(r.get(k)!=scope[k] for k in ("account","policy_revision","approval_id"))
                or r.get("recipe")!=m.get("recipe") or r.get("output_sha")!=out or r.get("remote_sha")!=out
                or r.get("bytes")!=m.get("bytes") or r.get("remote_bytes")!=m.get("bytes")
                or not positive(r.get("remote_bytes")) or not positive(r.get("bytes"))
                or not issha(key) or key!=idem(c["source_sha"],m.get("recipe"),out,path)):
                err("REMOTE_RECEIPT_MISMATCH",cid)
            if issha(key):
                if key in keys: err("DUPLICATE_IDEMPOTENCY_KEY",cid)
                keys.add(key)
            truth=objects.get(path,{})
            if (truth.get("state")!="VERIFIED" or truth.get("sha")!=out or truth.get("bytes")!=m.get("bytes")
                or not positive(truth.get("bytes")) or not issha(truth.get("sha"))
                or any(truth.get(k)!=scope[k] for k in ("account","policy_revision","approval_id"))):
                err("REMOTE_READBACK_MISSING_OR_MISMATCH",cid)
            if len(errs)==before:
                covered[cell]+=1
                verified.append({"capture_id":cid,"source_session_id":sid,"subject_id":cell[0],"category":cell[1],
                                 "main":choices[sid].get("main")==cid,"path":path,"output_sha":out,"bytes":m["bytes"],
                                 "recipe":m["recipe"],"source_sha":c["source_sha"],"roster_revision":rid})
        for c,r in targets.items():
            if covered[c]!=r["count"]:
                err("REQUIRED_CELL_COVERAGE_MISMATCH",c[0])
        for path in objects:
            if path not in object_paths: err("UNREFERENCED_REMOTE_OBJECT")
        state="HOLD" if errs else "DRAFT_READY"
        return result(state)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,IndexError):
        # No malformed object escapes as success. Do not log attacker text/paths.
        err("MALFORMED_INPUT")
        try: return result("HOLD")
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError,IndexError):
            return {"version":VERSION,"scope":"SYNTHETIC_MOCK_ONLY","state":"HOLD","errors":[{"code":"MALFORMED_INPUT"}],
                    "draft_refs":[],"external_submit_allowed":False,"approval_required":True,"raw_delete_allowed":False}

class Store:
    """Atomic local draft/exception snapshot; no external side effects.
    One authoritative revision per mock order. That authority must be served by
    trusted policy in deployment. Stale updates cannot replace new revision.
    """
    def __init__(self, path):
        self.db=sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS current_rev(order_id TEXT PRIMARY KEY, revision TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS latest(order_id TEXT PRIMARY KEY,revision TEXT NOT NULL,manifest TEXT NOT NULL,report TEXT NOT NULL)")
        self.db.commit()
    def close(self): self.db.close()
    def set_revision(self,order,rev,previous=None):
        if not isid(order) or not issha(rev): raise ValueError("authority")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row=self.db.execute("SELECT revision FROM current_rev WHERE order_id=?", (order,)).fetchone()
            if row and row[0]==rev: return
            if row and row[0]!=previous or not row and previous is not None: raise ValueError("STALE_AUTHORITY")
            self.db.execute("INSERT INTO current_rev VALUES(?,?) ON CONFLICT(order_id) DO UPDATE SET revision=excluded.revision",(order,rev))
            self.db.execute("DELETE FROM latest WHERE order_id=?", (order,))
    def prepare(self,roster,manifest,truth,authority,inject=None):
        order=roster["order"]
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row=self.db.execute("SELECT revision FROM current_rev WHERE order_id=?",(order,)).fetchone()
            if not row: raise ValueError("NO_AUTHORITY")
            report=reconcile(roster,row[0],manifest,truth,authority)
            # Stale input must not invalidate an already approved new revision.
            if roster.get("revision")!=row[0]:
                return report
            self.db.execute("INSERT INTO latest VALUES(?,?,?,?) ON CONFLICT(order_id) DO UPDATE SET revision=excluded.revision,manifest=excluded.manifest,report=excluded.report",(order,row[0],report.get("manifest_digest","invalid"),canonical(report)))
            if inject is not None: inject()
            return report
    def load(self,order):
        row=self.db.execute("SELECT report FROM latest JOIN current_rev USING(order_id) WHERE order_id=? AND latest.revision=current_rev.revision",(order,)).fetchone()
        return json.loads(row[0]) if row else None

def main():
    import argparse
    p=argparse.ArgumentParser(description="Mock roster and verified delivery draft gate, no network")
    p.add_argument("--input",required=True)
    p.add_argument("--revision",required=True)
    p.add_argument("--db",required=True)
    a=p.parse_args()
    payload=json.loads(Path(a.input).read_text())
    st=Store(a.db)
    try:
        st.set_revision(payload["roster"]["order"],a.revision)
        result=st.prepare(payload["roster"],payload["manifest"],payload["remote_truth"],payload["authority"])
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result["state"]=="DRAFT_READY" else 2
    finally: st.close()
if __name__=="__main__": raise SystemExit(main())
