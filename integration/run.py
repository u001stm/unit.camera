"""No external inputs or providers. Four explicit generated pairs, three mock report refs."""

from pathlib import Path
from copy import deepcopy
from time import perf_counter
from contextlib import contextmanager
import sys, os, subprocess, json, tempfile
from playwright.sync_api import sync_playwright

base = Path(__file__).resolve().parent
pins = base / "pins"
sys.path[:0] = [
    str(base.parent / "p0"),
    str(pins / "research/school-live-color"),
    str(pins / "research/school-live-lte-outbox"),
    str(pins / "p0-report"),
]
import fixtures as chart
import outbox as lte
import mock_provider
import report_gate as gate
from app import Kiosk
from core import Store, sha


def need(cond, reason):
    if not cond:
        raise ValueError(reason)


clock = {}


@contextmanager
def stage(name):
    start = perf_counter()
    yield
    clock[name] = round((perf_counter() - start) * 1000, 3)


ORDER = "fixture-order"
SCOPE = dict(
    provider="mock-yandex",
    account="fixture-account",
    policy_revision="fixture-policy-v1",
    approval_id="fixture-consent-v1",
    prefix="disk:/mock-unit/fixture-order/",
)
ROSTER = dict(
    version=1,
    mock=True,
    order=ORDER,
    shoot="card",
    start="2026-12-29T11:00:00+03:00",
    end="2026-12-29T12:00:00+03:00",
    cameras=["fixture-camera"],
    rules={
        "portrait": dict(
            subject="student", orientation="any", count=3, selection_3_1=True
        )
    },
    people=[
        dict(id="pupil1", role="student", status="present", categories=["portrait"]),
        dict(id="absent2", role="student", status="absent", categories=[]),
    ],
    groups=[],
    destination_scope=SCOPE,
)
REV = gate.digest(ROSTER)
ROSTER["revision"] = REV
RECIPE = dict(
    version=1, mode="BASELINE_ONLY", wb=[1, 1, 1, 1], ev=0, reference="fixture-baseline"
)
WHEN = "2026-12-29T11:30:00+03:00"
PICKS = [0, 2, 3]
LEAD = 2


def raw(root, mode):
    subprocess.run(
        [sys.executable, "-B", str(base / "raw.py"), str(root), mode],
        check=True,
        timeout=60,
    )


def golden():
    runs = json.loads((pins / "research/school-live-master/results.json").read_bytes())[
        "runs"
    ]
    rows = next(x for x in runs if x["n"] == 10)["queued"]["rows"]
    return {x["capture_id"]: x for x in rows}


def capture(root, st, sid):
    ref = chart.gen(999)
    cal = chart.calibrate(ref, chart.ctx(ref, 999, ref=True))
    pairdb = golden()
    frames = []
    pairs = {}
    checks = {}
    for i in range(4):
        seed = 1000 + i
        b = chart.gen(seed)
        leaf = f"DSC_{i+1:04}.DNG"
        dng = root / "input/SD/DCIM" / leaf
        original = dng.read_bytes()
        oracle = pairdb["mock-capture-" + str(i)]
        need(
            sha(original) == oracle["source_sha"]
            and oracle["recipe"] == gate.digest(RECIPE),
            "SOURCE_OR_RECIPE",
        )
        cid, g = st.issue(sid, "synthetic-pair")
        issued = st.q("select issued from tickets where id=?", (cid,)).fetchone()[0]
        ctx = chart.ctx(b, seed, cal=cal)
        ctx.update(capture_id=cid, session_id=sid)
        doc, _ = chart.ticket_event(b, ctx, generation=g)
        doc.pop("receipt_sha256")
        ticket = chart.seal(dict(doc, issued_ns=issued))
        o = dict(
            original_id=f"raw-{i}",
            source_sha=sha(original),
            leaf=leaf,
            source_bytes=len(original),
            capture_id=cid,
            source_session_id=sid,
            binding="EXPLICIT_VERIFIED_SOURCE_RECORD",
        )
        pair = dict(
            index=i,
            chart_seed=seed,
            preview_sha=sha(b),
            capture_time=WHEN,
            original=o,
            ticket=ticket,
            expected_output=oracle["output_sha"],
        )
        with st.db:
            st.q("insert into pair values(?,?)", (cid, gate.canonical(pair)))
        pairs[cid] = pair
        # No student key is issued until all display proofs have committed.
        st.receive((cid, g), b)
        row = st.q("select event,source from frames where id=?", (cid,)).fetchone()
        event = json.loads(row[0])
        need(
            sha(row[1]) == pair["preview_sha"] and event["issued_ns"] == issued,
            "SOURCE_CONFLICT",
        )
        event.update(original_id=o["original_id"], capture_time=WHEN)

        def process(evidence, ev):
            return chart.capture_preview(
                ev,
                row[1],
                ticket,
                evidence,
                cal,
                expected_ticket_sha256=pair["ticket"]["receipt_sha256"],
            )

        if i == 0:
            for k, c, e in [
                ("session", ctx, dict(event, source_session_id="foreign")),
                ("recipe", dict(ctx, light_block_id="other"), event),
            ]:
                bad, r = process(c, e)
                need(
                    bad is None and r["status"] == "HOLD_CAPTURE_BINDING",
                    "BINDING_BYPASS",
                )
                checks[k] = r["reasons"]
        display, receipt = process(ctx, event)
        need(
            display is not None
            and sha(display) == receipt["output_sha256"]
            and not receipt["auto_apply_master"],
            "DISPLAY_BINDING",
        )
        ev = chart.project_correction(event, receipt)
        with st.db:
            st.q(
                "update frames set display=?,event=? where id=?",
                (display, gate.canonical(ev), cid),
            )
        frames.append(
            dict(
                event=ev,
                original=o,
                category="portrait",
                required=True,
                recipe=deepcopy(RECIPE),
            )
        )
    return frames, pairs, checks


def select(st, sid, pairs, browser):
    kiosk = Kiosk(st)
    try:
        page = browser.new_page()
        page.set_default_timeout(5000)
        images = []
        page.on(
            "response",
            lambda r: (
                images.append(r)
                if r.url.startswith("blob:")
                and r.headers.get("content-type") == "image/jpeg"
                else None
            ),
        )
        page.goto(kiosk.show(sid))
        box = page.locator("article")
        box.nth(3).wait_for()
        page.evaluate(
            "async()=>Promise.all([...document.querySelectorAll('article img')].map(im=>im.decode()))"
        )
        hashes = [sha(r.body()) for r in images]
        need(
            hashes
            == [sha(r[0]) for r in st.q("select display from frames order by rowid")],
            "GALLERY_BYTES",
        )
        with stage("automated_selection"):
            for j in PICKS:
                box.nth(j).locator("button").first.click()
            box.nth(LEAD).locator("button").last.click()
            page.locator("#save").click()
            page.get_by_text("Сохранено").wait_for()
            st.confirm(sid)
        c = st.gallery(sid)["choice"]
        ids = list(pairs)
        need(c == dict(ids=[ids[i] for i in PICKS], main=ids[LEAD]), "WRONG_CHOICE")
        need(
            {r[0] for r in st.q("select id from jobs where sid=?", (sid,))}
            == set(c["ids"]),
            "OUTBOX_SELECTION",
        )
        page.close()
        return dict(
            source_session_id=sid, confirmed=True, selected=c["ids"], main=c["main"]
        )
    finally:
        kiosk.http.shutdown()
        kiosk.http.server_close()


def authority(st, sid):
    row = st.q(
        "select roster,choice,confirmed from sessions where id=?", (sid,)
    ).fetchone()
    need(row[0] == 1 and row[2] == 1, "NO_AUTHORITY")
    c = json.loads(row[1])
    captures = []
    for r in st.q(
        "select tickets.id,tickets.sid,tickets.generation,pair.data from tickets join pair using(id) where sid=?",
        (sid,),
    ):
        p = json.loads(r[3])
        o = p["original"]
        need(
            (r[0], r[1]) == (o["capture_id"], o["source_session_id"]), "FOREIGN_TICKET"
        )
        captures.append(
            dict(
                version=1,
                capture_id=r[0],
                source_session_id=r[1],
                source_sha=o["source_sha"],
                generation=r[2],
                camera="fixture-camera",
                capture_time=p["capture_time"],
                source_binding_verified=True,
            )
        )
    return dict(
        version=1,
        mock=True,
        source="mock-core-db-v1",
        order=ORDER,
        roster_revision=REV,
        destination_scope=deepcopy(SCOPE),
        sessions=[
            dict(
                id=sid,
                subject_id="pupil1",
                category="portrait",
                order=ORDER,
                shoot="card",
                roster_revision=REV,
                confirmed=True,
            )
        ],
        captures=captures,
        selections=[
            dict(
                source_session_id=sid,
                capture_ids=c["ids"],
                main=c["main"],
                confirmed=True,
                roster_revision=REV,
            )
        ],
        recipe_by_capture={x["capture_id"]: gate.digest(RECIPE) for x in captures},
    )


def verify(p, pair, b, root):
    # Explicit generated-card oracle. This gate does not accept arbitrary master proofs.
    o = pair["original"]
    oracle = golden()["mock-capture-" + str(pair["index"])]
    need(
        p["delivery_authorized"] is False
        and p["quality"] == "HOLD_UNCALIBRATED"
        and p["retouch"] == "OFF_UNQUALIFIED",
        "LIVE_FORBIDDEN",
    )
    need(
        p["source_id"] == pair["preview_sha"]
        and all(
            p[k] == o[k]
            for k in [
                "capture_id",
                "source_session_id",
                "original_id",
                "source_sha",
                "source_bytes",
            ]
        ),
        "MASTER_IDENTITY",
    )
    need(
        sha((root / "input/SD/DCIM" / o["leaf"]).read_bytes())
        == o["source_sha"]
        == oracle["source_sha"],
        "ORIGINAL_CHANGED",
    )
    info = lte.inspect_jpeg(b)
    need(
        p["recipe"] == gate.digest(RECIPE)
        and p["capture_exif"] == {"36867": "2026:12:29 11:30:00", "36881": "+03:00"},
        "RECIPE_OR_TIME",
    )
    for k in (
        "output_sha",
        "pixel_sha",
        "icc_sha",
        "exif_sha",
        "geometry",
        "bytes",
        "capture_exif",
        "recipe",
    ):
        need(p[k] == oracle[k], "GOLDEN_" + k)
    need(
        all(
            p[k] == info[k + "256"]
            for k in ["output_sha", "pixel_sha", "icc_sha", "exif_sha"]
        )
        and len(b) == p["bytes"]
        and p["geometry"] == [info["width"], info["height"]],
        "INDEPENDENT_DECODE",
    )
    return info


def deliver(root, proofs, pairs, selection):
    provider = mock_provider.LocalProvider(root / "remote.db")
    now = [1000.0]

    def openq():
        return lte.Outbox(root / "lte.db", clock=lambda: now[0])

    q = openq()
    client = lte.LoopbackProvider(provider.port, provider.token)
    masters = []
    expected = {}
    try:
        for p in proofs:
            cid = p["capture_id"]
            sid = p["source_session_id"]
            b = (root / "outputs" / p["path"]).read_bytes()
            info = verify(p, pairs[cid], b, root)
            need(
                p["selected"] == (cid in selection["selected"])
                and p["main"] == (cid == selection["main"]),
                "SELECTION_BINDING",
            )
            if not p["selected"]:
                continue
            dest = SCOPE["prefix"] + sid + "/" + cid + ".jpg"
            expected[dest] = pairs[cid]["expected_output"]
            m = dict(
                schema=lte.VERSION,
                synthetic_only=True,
                declared_consent=True,
                verified_master=True,
                quality_receipt="fixture-exact",
                **{k: v for k, v in SCOPE.items() if k != "prefix"},
                source_sha256=p["source_sha"],
                recipe_sha256=p["recipe"],
                capture_id=cid,
                session_id=sid,
                roster_revision=REV,
                category="portrait",
                destination=dest,
                **info,
            )
            q.enqueue(m, b)
            masters.append(
                dict(
                    version=1,
                    mock=True,
                    capture_id=cid,
                    source_session_id=sid,
                    source_sha=p["source_sha"],
                    recipe=p["recipe"],
                    output_sha=p["output_sha"],
                    pixel_sha=p["pixel_sha"],
                    icc_sha=p["icc_sha"],
                    bytes=p["bytes"],
                    dimensions=p["geometry"],
                    orientation=1,
                    roster_revision=REV,
                    state="VERIFIED",
                    quality_state="VERIFIED",
                    source_verified=True,
                    capture_metadata_verified=True,
                    full_decode_verified=True,
                    quality_scope="SYNTHETIC_BYTE_ORACLE_ONLY",
                    delivery_authorized=False,
                )
            )
        need(len(expected) == 3, "WRONG_COUNT")
        provider.add("PUT", next(iter(expected)), "drop_after_commit")
        worker = lte.Worker(q, client)
        for _ in range(3):
            worker.step()
        states = sorted(x["state"] for x in q.status())
        need(states == ["UNCERTAIN", "VERIFIED", "VERIFIED"], str(states))
        q.close()
        now[0] += 60
        q = openq()
        lte.Worker(q, client).step()
        need(all(x["state"] == "VERIFIED" for x in q.status()), "RECOVERY")
        receipts = [json.loads(x["receipt"]) for x in q.status()]
        observed = provider.truth()
        need({k: v["sha256"] for k, v in observed.items()} == expected, "REMOTE_BYTES")
        need(
            sum(x["method"] == "PUT" for x in provider.calls) == 3
            and all(r["verified_by"] == "full_original_GET" for r in receipts),
            "DUPLICATE_PUT",
        )
        truth = gate.from_outbox_readback(ORDER, SCOPE, observed)
        return (
            masters,
            receipts,
            truth,
            dict(before_restart=states, calls=provider.calls, originals=observed),
        )
    finally:
        q.close()
        provider.close()


def report(root, auth, frames, choice, masters, receipts, truth):
    s = choice["source_session_id"]
    session = dict(
        id=s,
        subject_id="pupil1",
        category="portrait",
        order=ORDER,
        shoot="card",
        roster_revision=REV,
        confirmed=choice["confirmed"],
    )
    captures = []
    for f in frames:
        e, o = f["event"], f["original"]
        captures.append(
            dict(
                version=1,
                capture_id=e["capture_id"],
                source_session_id=e["source_session_id"],
                source_sha=o["source_sha"],
                generation=e["generation"],
                camera="fixture-camera",
                capture_time=e["capture_time"],
                source_binding_verified=o["binding"]
                == "EXPLICIT_VERIFIED_SOURCE_RECORD",
            )
        )
    selection = dict(
        source_session_id=s,
        capture_ids=choice["selected"],
        main=choice["main"],
        confirmed=True,
        roster_revision=REV,
    )
    manifest = dict(
        version=1,
        mock=True,
        order=ORDER,
        shoot="card",
        roster_revision=REV,
        sessions=[session],
        captures=captures,
        selections=[selection],
        masters=masters,
        receipts=receipts,
    )
    db = gate.Store(root / "draft.db")
    failures = {}
    try:
        try:
            db.prepare(ROSTER, manifest, truth, auth)
        except ValueError as e:
            failures["missing_revision"] = str(e)
        need(failures.get("missing_revision") == "NO_AUTHORITY", "AUTHORITY_BYPASS")
        db.set_revision(ORDER, REV)
        for label, group, field, value in [
            ("session", "captures", "source_session_id", "foreign"),
            ("recipe", "masters", "recipe", "a" * 64),
            ("path", "receipts", "path", "disk:/mock-unit/foreign/sid/file.jpg"),
            ("hash", "receipts", "remote_sha", "0" * 64),
            ("quality", "masters", "quality_state", "HOLD_UNCALIBRATED"),
        ]:
            bad = deepcopy(manifest)
            bad[group][0][field] = value
            r = db.prepare(ROSTER, bad, truth, auth)
            need(r["state"] == "HOLD" and not r["draft_refs"], label)
            failures[label] = [e["code"] for e in r["errors"]]
        poisoned = deepcopy(truth)
        poisoned["objects"][0]["sha"] = "0" * 64
        r = db.prepare(ROSTER, manifest, poisoned, auth)
        need(r["state"] == "HOLD" and not r["draft_refs"], "READBACK_BYPASS")
        failures["readback"] = [e["code"] for e in r["errors"]]
        r = db.prepare(ROSTER, manifest, truth, auth)
        need(
            r["state"] == "DRAFT_READY"
            and not r["external_submit_allowed"]
            and not r["raw_delete_allowed"],
            str(r["errors"]),
        )
        need(
            {x["capture_id"]: x["main"] for x in r["draft_refs"]}
            == {i: i == choice["main"] for i in choice["selected"]},
            "DRAFT_ORACLE",
        )
        return r, failures, manifest
    finally:
        db.close()


def run(root, browser):
    with stage("generate_dng"):
        raw(root, "generate")
    need(
        ROSTER["people"][0]
        == dict(id="pupil1", role="student", status="present", categories=["portrait"])
        and ROSTER["mock"] is True,
        "ROSTER_SCOPE",
    )
    st = Store(root / "capture.db")
    st.q("create table pair(id text primary key references tickets,data text)")
    sid = st.start(1)
    with stage("chart_generation_color_and_store"):
        frames, pairs, checks = capture(root, st, sid)
    with stage("gallery_and_selection_including_shutdown"):
        choice = select(st, sid, pairs, browser)
    with st.db:
        need(
            st.q(
                "update sessions set active=null where id=? and active=1 and confirmed=1",
                (sid,),
            ).rowcount
            == 1,
            "SEAL",
        )
    auth = authority(st, sid)
    st.db.close()
    request = dict(
        schema="unit.school.master/1",
        scope="generated",
        contract_revision=REV,
        sessions=[choice],
        frames=frames,
    )
    (root / "request.json").write_text(gate.canonical(request))
    with stage("rc3_process_including_start"):
        raw(root, "render")
    result = json.loads((root / "proofs.json").read_bytes())
    proofs = [x["proof"] for x in result["rows"]]
    need(
        len(proofs) == 4 and {p["capture_id"] for p in proofs} == set(pairs),
        "MISSING_MASTER",
    )
    with stage("oracle_lte_restart_readback_and_shutdown"):
        masters, receipts, truth, delivery = deliver(root, proofs, pairs, choice)
    with stage("report_including_negative_checks"):
        draft, failures, manifest = report(
            root, auth, frames, choice, masters, receipts, truth
        )
    return dict(
        scope="GENERATED_LOCAL_ONLY",
        production=False,
        delivery_authorized=False,
        human_minutes=None,
        chromium=browser.version,
        roster=ROSTER,
        authority=auth,
        pairs=pairs,
        color=[f["event"]["correction"] for f in frames],
        master_proofs=proofs,
        queue_wall_s=result["wall_s"],
        delivery=delivery,
        manifest=manifest,
        draft=draft,
        negative_cases=dict(color=checks, report=failures),
    )


if __name__ == "__main__":
    with stage("end_to_end_including_browser"):
        with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME"))
            result = run(Path(d), browser)
            browser.close()
    result["ms"] = clock
    Path("result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result["draft"]["state"], clock)
