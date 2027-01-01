import unittest, os, subprocess, sys, tempfile, sqlite3, threading
from unittest.mock import patch
from http.client import HTTPConnection
from app import Simulator, Kiosk, Handler, shoot
from mock import provider
from transport import Sony, PC
from core import Store, fixture, sha, decode, profile, preview, json, Path, time, uid
from pipeline import (
    plan,
    prepare,
    pump,
    MockDisk,
    SyntheticMaster,
    Roster,
    draft,
    Fault,
    RECIPE,
)
from jsonschema import validate

schema = json.loads(Path("event-v1.schema.json").read_text())


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "store.db"
        self.st = Store(self.path)
        self.addCleanup(lambda: self.st.db.close())
        self.a = self.st.start(1)
        self.cam = Simulator()
        self.cam.connect(True)

    def restart(self):
        self.st.db.close()
        self.st = Store(self.path)

    def populate(self):
        self.ids = [shoot(self.st, self.a, self.cam) for _ in range(4)]
        self.b = self.st.start(2)
        self.st.choose(self.a, self.ids[:3], self.ids[1])

    def ready(self):
        self.populate()
        self.st.confirm(self.a)
        plan(self.st, self.a, True)
        prepare(self.st, self.a, SyntheticMaster())
        self.disk = MockDisk()

    def test_late_light(self):
        st = self.st
        l1, l2 = profile(fixture(1), "A", True), profile(fixture(1, 232), "B", True)
        st.light, st.block = l1, "A"
        a = st.issue(self.a, "test")
        b = st.start(2)
        st.light, st.block = l2, "B"
        t = st.issue(b, "test")
        st.receive(t, fixture(2))
        st.receive(a, fixture(1))
        for ticket, n, p in [(a, 1, l1), (t, 2, l2)]:
            r = st.q(
                "select display,event from frames where id=?", (ticket[0],)
            ).fetchone()
            self.assertEqual(r[0], preview(fixture(n), p, p["block"])[0])
            self.assertEqual(json.loads(r[1])["correction"]["gain"], p["gain"])
            validate(json.loads(r[1]), schema)
        self.assertNotEqual(l1["gain"], l2["gain"])
        self.assertEqual(st.gallery(b)["frames"], [t[0]])

    def test_profile(self):
        b = fixture(1)
        p = profile(b, "A", True)
        self.assertIsNone(profile(b, "A", False))
        self.assertIsNone(profile(fixture(1, 255), "A", True))
        self.assertEqual(preview(b)[1]["reason"], "missing_recipe")
        self.assertEqual(preview(b, p, "B")[0], preview(b)[0])
        self.assertEqual(preview(fixture(2, 250), p, "A")[1]["reason"], "clipping")
        self.assertEqual(
            decode(preview(b, p, "A")[0]).getpixel((380, 40)), (242, 242, 242)
        )

    def test_conflict(self):
        t = self.st.issue(self.a, "simulator")
        self.assertRaises(Exception, self.st.receive, t, b"bad")
        self.assertRaises(ValueError, self.st.receive, t, fixture(1)[:-5])
        self.assertTrue(self.st.receive(t, fixture(1)))
        self.assertFalse(self.st.receive(t, fixture(1)))
        self.assertRaises(ValueError, self.st.receive, t, fixture(2))
        self.assertRaises(
            ValueError, self.st.receive, self.st.issue(self.a, "simulator"), fixture(1)
        )
        self.assertRaises(ValueError, self.st.receive, (uid(), t[1]), fixture(1))
        old = self.st.issue(self.a, "simulator")
        self.restart()
        self.assertRaises(ValueError, self.st.receive, old, fixture(4))

    def test_roster(self):
        for roster in [
            Roster("mock", 1, (1,), False),
            Roster("mock", 1, (1, 1), True),
            Roster("mock", 2, (1,), True),
        ]:
            self.assertRaises(ValueError, roster.open, self.st, 1)

    def test_choice(self):
        self.populate()
        a, b, c, d = self.ids
        foreign = shoot(self.st, self.b, self.cam)
        for ids, m in [
            ([a, b], a),
            ([a, b, c, d], a),
            ([a, a, c], c),
            ([a, b, c], d),
            ([a, b, c], [a, b]),
            ([a, b, foreign], a),
        ]:
            self.assertRaises(ValueError, self.st.choose, self.a, ids, m)
        self.st.choose(self.a, [a, c, d], d)
        self.st.confirm(self.a)
        self.assertRaises(ValueError, self.st.choose, self.a, [a, c, d], a)
        self.restart()
        self.assertEqual(self.st.gallery(self.a)["choice"]["main"], d)
        self.assertEqual({r[0] for r in self.st.q("select id from jobs")}, {a, c, d})

    def test_atomic(self):
        self.populate()
        self.st.q(
            "CREATE TRIGGER fail BEFORE INSERT ON jobs BEGIN SELECT RAISE(ABORT,'disk full'); END"
        )
        self.assertRaises(
            sqlite3.IntegrityError, self.st.choose, self.a, self.ids[1:], self.ids[1]
        )
        self.restart()
        self.assertEqual(self.st.gallery(self.a)["choice"]["ids"], self.ids[:3])
        self.assertEqual(self.st.q("select count(*) from jobs").fetchone()[0], 3)

    def test_process_death(self):
        self.st.db.close()
        r = subprocess.run(
            [
                sys.executable,
                "-c",
                """import os,sys
from app import *
st=Store(sys.argv[1])
s=st.start(10)
c=Simulator()
c.connect(True)
ids=[shoot(st,s,c) for _ in range(3)]
st.choose(s,ids,ids[0])
st.q("delete from jobs")
os._exit(37)""",
                str(self.path),
            ]
        )
        self.assertEqual(r.returncode, 37)
        self.restart()
        self.assertEqual(self.st.q("select count(*) from jobs").fetchone()[0], 3)
        self.assertEqual(self.st.q("pragma integrity_check").fetchone()[0], "ok")

    def test_pc(self):
        f = self.path.with_name("A.jpg")
        f.write_bytes(fixture(1))
        cam = PC(f.parent, f.name, sha(f.read_bytes()))
        self.assertRaises(ValueError, cam.connect, False)
        self.assertRaises(ValueError, PC(f.parent, "../A.jpg", "").connect, True)
        cam.connect(True)
        shoot(self.st, self.a, cam)
        f.write_bytes(fixture(2))
        self.assertRaises(ValueError, cam.capture)

    def test_rpc(self):
        with provider() as (m, c):
            self.assertRaises(ValueError, c.connect, False)
            m.pending = True
            m.image = fixture(1)
            c.connect(True)
            shoot(self.st, self.a, c)
            self.assertIn("setPostviewImageSize", m.calls)
            self.assertEqual(m.calls[-2:], ["actTakePicture", "awaitTakePicture"])
            m.results["getEvent"] = [
                dict(type="availableApiList", names=["getEvent"]),
                dict(cameraStatus="IDLE"),
            ]
            self.assertRaises(ValueError, c.capture)
            self.assertEqual(m.calls.count("actTakePicture"), 1)
            c.disconnect()
            self.assertRaises(ValueError, c.capture)
            c.connect(True)
            m.status = 302
            self.assertRaises(ValueError, c.capture)

    def test_bad_urls(self):
        self.assertRaises(ValueError, Sony, "8.8.8.8", [80])
        with provider() as (m, c):
            bad = [
                "https://127.0.0.1/",
                "http://10.1.1.1/a",
                "http://127.0.0.1:1/x",
                m.action + "@example.org/x",
                m.action + "/../x",
                m.action + "/x#y",
                "file:///x",
            ]
            for u in bad:
                self.assertRaises(ValueError, c.validate, u)
            loc = m.location
            m.location = bad[1]
            self.assertRaises(ValueError, c.connect, True)
            m.location = loc
            action = m.action
            m.action = bad[1]
            self.assertRaises(ValueError, c.connect, True)
            m.action = action
            c.connect(True)
            m.postview = bad[1]
            self.assertRaises(ValueError, c.capture)
            m.postview = action + "/x"
            m.image = b"bad"
            self.assertRaises(ValueError, shoot, self.st, self.a, c)

    def test_reader(self):
        self.populate()
        k = Kiosk(self.st)
        self.addCleanup(k.http.server_close)
        self.addCleanup(k.http.shutdown)
        k.show(self.a)
        a = k.key

        def read(key, path):
            conn = HTTPConnection(*k.http.server_address, timeout=5)
            conn.request("GET", "/" + path, headers={"Authorization": "Bearer " + key})
            r = conn.getresponse()
            r.read()
            conn.close()
            return r.status

        entered, release = threading.Event(), threading.Event()
        orig = Handler.answer

        def blocked(h, *args, **kw):
            entered.set()
            release.wait(2)
            return orig(h, *args, **kw)

        with patch.object(Handler, "answer", blocked):
            t = threading.Thread(target=read, args=(a, self.ids[0]))
            t.start()
            self.assertTrue(entered.wait(2))
            start = time.perf_counter()
            new = self.st.start(3)
            k.show(new)
            self.st.issue(new, "simulator")
            delay = (time.perf_counter() - start) * 1000
            release.set()
            t.join()
            print("blocked reader next session + ticket ms", round(delay, 3))
            self.assertLess(delay, 500)
        self.assertEqual(read(a, "gallery"), 403)
        self.assertEqual(read(k.key, self.ids[0]), 403)
        self.assertEqual(read(k.key, "gallery"), 200)

    def test_queue(self):
        self.ready()
        self.disk.fault = "lost_ack"
        pump(self.st, self.disk, 0)
        self.restart()
        pump(self.st, self.disk, 3)
        self.assertEqual(self.disk.writes, 4)
        report = draft(self.st, self.a, self.disk, True)
        for r in report["receipts"]:
            validate(r, schema)
            self.assertEqual(
                r["idempotency_key"],
                sha(
                    json.dumps(
                        [r["source_sha"], RECIPE, r["output_sha"], r["path"]],
                        separators=(",", ":"),
                    ).encode()
                ),
            )
        self.disk.files[report["receipts"][0]["path"]] = b"partial"
        self.assertRaises(ValueError, draft, self.st, self.a, self.disk, True)

    def test_faults(self):
        self.ready()
        for status in [429, 503, 408, 401, 403, 507]:
            self.disk.fault = Fault(status, 90)
            self.st.q("update jobs set state='PLANNED',due=0")
            pump(self.st, self.disk, 0)
            r = self.st.q("select state,due from jobs").fetchone()
            if status in [429, 503, 408]:
                self.assertEqual(r[0], "RETRY")
                self.assertGreaterEqual(r[1], 90)
            else:
                self.assertEqual(r[0], "HOLD_" + str(status))

    def test_no_overwrite(self):
        self.ready()
        path = self.st.q("select path from jobs").fetchone()[0]
        self.disk.files[path] = b"other"
        pump(self.st, self.disk)
        self.assertEqual(self.disk.files[path], b"other")
        self.assertEqual(
            self.st.q("select state from jobs where path=?", (path,)).fetchone()[0],
            "HOLD_PARITY",
        )
        self.assertRaises(ValueError, draft, self.st, self.a, self.disk, True)
