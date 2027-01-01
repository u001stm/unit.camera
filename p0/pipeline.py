"""Isolated P0 synthetic worker. No cloud implementation or credentials accepted."""

from core import check, sha, decode, fixture, json, time, Store, Path
from typing import Protocol
from dataclasses import dataclass
import tempfile


@dataclass(frozen=True)
class Roster:
    order: str
    revision: int
    rows: tuple
    consent: bool

    def open(self, st, row):
        check(
            self.consent
            and self.order == "mock"
            and self.revision == 1
            and self.rows.count(row) == 1
        )
        return st.start(row)


class Master(Protocol):
    def render(self, event: dict) -> bytes: ...


class SyntheticMaster:
    def render(self, event):
        check(event["transport"] == "simulator")
        # Independent synthetic payload. Not a RAW conversion or a preview copy.
        return fixture(int(event["sha256"][:6], 16) + 100, 200)


class Fault(Exception):
    def __init__(self, status, wait=0):
        self.status = status
        self.wait = wait


class PrivateProvider(Protocol):
    def stat(self, path: str) -> tuple[int, str] | None: ...
    def put_if_absent(self, path: str, b: bytes, key: str): ...


class MockDisk:
    def __init__(self):
        self.files = {}
        self.fault = None
        self.writes = 0

    def stat(self, path):
        if path in self.files:
            return len(self.files[path]), sha(self.files[path])

    def put_if_absent(self, path, b, key):
        if path in self.files:
            raise Fault(409)
        if self.fault and self.fault != "lost_ack":
            raise self.fault
        self.files[path] = b
        self.writes += 1
        if self.fault == "lost_ack":
            raise TimeoutError


RECIPE = sha(b"mock-v1-retouch-off")


def plan(st, s, all_required=False):
    with st.lock, st.db:
        g = st.gallery(s)
        check(g["confirmed"])
        check(not st.q("select active from sessions where id=?", (s,)).fetchone()[0])
        check(
            not st.q(
                "select 1 from tickets left join frames using(id) where sid=? and sha is null",
                (s,),
            ).fetchone()
        )
        if all_required:
            st.q(
                "insert or ignore into jobs(id,sid,source_sha) select id,sid,sha from tickets join frames using(id) where sid=?",
                (s,),
            )


def prepare(st, s, renderer: Master):
    with st.lock:
        rows = st.q(
            """select jobs.id,source_sha,event from jobs join frames using(id) join sessions on jobs.sid=sessions.id where jobs.sid=? and confirmed=1 and active is null and state='WAIT_MASTER'""",
            (s,),
        ).fetchall()
    for i, h, e in rows:
        try:
            event = json.loads(e)
            check(h == event["sha256"] and s == event["source_session_id"])
            payload = renderer.render(event)
            decode(payload)
            check(sha(payload) != h)
            name = i + ".jpg"
            with st.lock, st.db:
                st.q(
                    "update jobs set name=?,path=?,size=?,digest=?,master=?,state='PLANNED' where id=? and state='WAIT_MASTER'",
                    (
                        name,
                        "disk:/mock-unit/mock/" + s + "/" + name,
                        len(payload),
                        sha(payload),
                        payload,
                        i,
                    ),
                )
        except Exception:
            with st.lock, st.db:
                st.q(
                    "update jobs set state='HOLD_MASTER' where id=? and state='WAIT_MASTER'",
                    (i,),
                )


def pump(st, disk: PrivateProvider, now=None):
    check(type(disk) is MockDisk)
    now = time.time() if now is None else now
    with st.lock:
        ids = st.q(
            "select id from jobs where state in ('PLANNED','RETRY','SENDING') and due<=?",
            (now,),
        ).fetchall()
    for (i,) in ids:
        with st.lock, st.db:
            if not st.q(
                "update jobs set state='SENDING',attempt=attempt+1,due=? where id=? and due<=? and state in ('PLANNED','RETRY','SENDING')",
                (now + 60, i, now),
            ).rowcount:
                continue
            r = st.q("select * from jobs where id=?", (i,)).fetchone()
        path = r["path"]
        receipt = None
        due = 0
        try:
            check(
                path == "disk:/mock-unit/mock/" + r["sid"] + "/" + i + ".jpg"
                and r["name"] == i + ".jpg"
            )
            check(sha(r["master"]) == r["digest"] and len(r["master"]) == r["size"])
            key = sha(
                json.dumps(
                    [r["source_sha"], RECIPE, r["digest"], path], separators=(",", ":")
                ).encode()
            )
            remote = disk.stat(path)
            if remote is None:
                disk.put_if_absent(path, r["master"], key)
                remote = disk.stat(path)
            if remote is None:
                raise TimeoutError
            check(remote == (r["size"], r["digest"]))
            state = "VERIFIED"
            receipt = json.dumps(
                dict(
                    version=1,
                    capture_id=i,
                    source_session_id=r["sid"],
                    source_sha=r["source_sha"],
                    bytes=r["size"],
                    output_sha=r["digest"],
                    remote_bytes=remote[0],
                    remote_sha=remote[1],
                    recipe=RECIPE,
                    path=path,
                    state=state,
                    idempotency_key=key,
                    mock=True,
                )
            )
        except (TimeoutError, Fault) as e:
            status = getattr(e, "status", 408)
            state = (
                "RETRY"
                if status in (408, 409, 429, 500, 502, 503, 504) and r["attempt"] < 8
                else f"HOLD_{status}"
            )
            due = now + max(getattr(e, "wait", 0), min(300, 2 ** r["attempt"]))
        except ValueError:
            state = "HOLD_PARITY"
        with st.lock, st.db:
            st.q(
                "update jobs set state=?,due=?,receipt=? where id=? and attempt=?",
                (state, due, receipt, i, r["attempt"]),
            )


def draft(st, s, disk, all_required=False):
    with st.lock:
        plan(st, s, all_required)
        g = st.gallery(s)
        expected = set(g["frames"] if all_required else g["choice"]["ids"])
        rows = st.q(
            "select id,receipt from jobs where sid=? and state='VERIFIED'", (s,)
        ).fetchall()
        check({i for i, _ in rows} == expected)
        receipts = [json.loads(r) for _, r in rows]
        roster = st.q("select roster from sessions where id=?", (s,)).fetchone()[0]
    check(
        type(disk) is MockDisk
        and {p for p in disk.files if p.startswith("disk:/mock-unit/mock/" + s + "/")}
        == {r["path"] for r in receipts}
    )
    check(all(disk.stat(r["path"]) == (r["bytes"], r["output_sha"]) for r in receipts))
    return dict(
        draft=True,
        submitted=False,
        order="mock",
        revision=1,
        row=roster,
        portrait=g["choice"],
        receipts=receipts,
    )


if __name__ == "__main__":
    from app import shoot, Simulator
    from concurrent.futures import ThreadPoolExecutor

    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(1) as pool:
        st = Store(Path(d) / "demo.db")
        roster = Roster("mock", 1, (1, 2), True)
        s = roster.open(st, 1)
        cam = Simulator()
        cam.connect(True)
        start = time.perf_counter()
        ids = [shoot(st, s, cam) for _ in range(4)]
        second = roster.open(st, 2)
        st.choose(s, ids[:3], ids[1])
        st.confirm(s)
        plan(st, s, True)
        future = pool.submit(prepare, st, s, SyntheticMaster())
        shoot(st, second, cam)
        future.result()
        disk = MockDisk()
        pump(st, disk)
        report = draft(st, s, disk, True)
        report.update(
            machine_ms=(time.perf_counter() - start) * 1000,
            human_minutes=None,
            retouch=False,
            raw=False,
        )
        print(json.dumps(report, indent=2))
