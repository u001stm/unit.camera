import json, threading, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from core import Store, check, uid, fixture, Path, profile


class Kiosk:
    def __init__(self, store, port=0):
        self.store = store
        self.key = self.sid = None
        self.http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.http.kiosk = self
        self.url = "http://127.0.0.1:" + str(self.http.server_port)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def show(self, s):
        with self.store.lock:
            self.store.gallery(s)
            self.sid = s
            self.key = uid()
            return self.url + "/#" + self.key


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, b, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src blob:; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        k = self.server.kiosk
        st = k.store
        try:
            check("http://" + self.headers["Host"] == k.url)
            if self.path in ("/", "/ui.js", "/sw.js", "/manifest.webmanifest"):
                file = self.path[1:] or "index.html"
                return self.answer(
                    Path(__file__).with_name(file).read_bytes(),
                    {
                        "html": "text/html;charset=utf-8",
                        "js": "application/javascript",
                        "webmanifest": "application/manifest+json",
                    }[file.split(".")[1]],
                )
            if self.command == "POST":
                n = int(self.headers["Content-Length"])
                check(0 < n < 2048 and self.headers["Origin"] == k.url)
                data = json.loads(self.rfile.read(n))
            with st.lock:
                check(k.key and self.headers.get("Authorization") == "Bearer " + k.key)
                s = k.sid
                if self.path == "/gallery":
                    if self.command == "POST":
                        st.choose(s, data["ids"], data["main"])
                    response = (json.dumps(st.gallery(s)).encode(), "application/json")
                else:
                    r = st.q(
                        "select display from frames join tickets using(id) where sid=? and id=?",
                        (s, self.path[1:]),
                    ).fetchone()
                    check(r)
                    response = (r[0], "image/jpeg")
            self.answer(*response)
        except Exception:
            self.answer(b"{}", status=403)

    do_POST = do_GET


class Simulator:
    kind = "simulator"

    def __init__(self):
        self.i = 0
        self.online = False

    def connect(self, consent):
        check(consent)
        self.online = True

    def capture(self):
        check(self.online)
        self.i += 1
        return fixture(self.i)

    def disconnect(self):
        self.online = False


def shoot(st, s, cam):
    t = st.issue(s, cam.kind)
    st.receive(t, cam.capture())
    return t[0]


if __name__ == "__main__":
    os.umask(0o077)
    st = Store("local.db")
    kiosk = Kiosk(st, 8765)
    from transport import Sony, PC
    from pipeline import MockDisk, plan, prepare, pump, draft, SyntheticMaster, Roster
    from concurrent.futures import ThreadPoolExecutor

    disk = MockDisk()
    workers = ThreadPoolExecutor(1)
    roster = Roster("mock", 1, tuple(range(1, 1000)), True)
    active = None

    def process(s):
        try:
            plan(st, s, True)
            prepare(st, s, SyntheticMaster())
            pump(st, disk)
            result = draft(st, s, disk, True)
            output = Path("draft-" + s + ".json")
            output.write_text(json.dumps(result, indent=2))
            print(output, flush=True)
        except Exception as err:
            print("Draft HOLD", type(err).__name__, flush=True)

    cam = Simulator()
    cam.i = st.q("select count(*) from tickets").fetchone()[0]
    cam.connect(True)
    sessions = [r[0] for r in st.q("select id from sessions order by rowid")]
    print("new N | shoot | show N (session index) | list | confirm N | quit")
    print(
        "verify N id1 id2 id3 main | draft N | import N filename.jpg sha256 | sony IP ports_csv CONSENT | stop | chart | reset"
    )

    def session(n):
        check(1 <= int(n) <= len(sessions))
        return sessions[int(n) - 1]

    for line in sys.stdin:
        try:
            cmd, *args = line.split()
            if cmd == "new":
                active = roster.open(st, int(args[0]))
                sessions.append(active)
                print("Session", len(sessions))
            elif cmd == "draft":
                workers.submit(process, session(args[0]))
            elif cmd == "show":
                print(kiosk.show(session(args[0])))
            elif cmd == "list":
                for j, s in enumerate(sessions):
                    print(
                        j + 1,
                        st.q("select roster from sessions where id=?", (s,)).fetchone()[
                            0
                        ],
                        st.gallery(s),
                    )
            elif cmd == "confirm":
                st.confirm(session(args[0]))
            elif cmd == "verify":
                st.choose(session(args[0]), args[1:4], args[4])
            elif cmd == "chart":
                check(isinstance(cam, Simulator))
                from core import fixture

                st.block = "fixture"
                st.light = profile(fixture(0), st.block, True)
            elif cmd == "reset":
                st.block = st.light = None
            elif cmd == "stop":
                cam.disconnect()
                st.generation = uid()
            elif cmd == "sony":
                check(args[2] == "CONSENT")
                cam.disconnect()
                st.generation = uid()
                st.block = st.light = None
                cam = Sony(args[0], list(map(int, args[1].split(","))))
                print(cam.connect(True))
            elif cmd == "import":
                pc = PC("inbox", args[1], args[2])
                pc.connect(True)
                check(active == session(args[0]))
                print(shoot(st, active, pc))
            elif cmd == "shoot":
                check(active)
                print(shoot(st, active, cam))
            elif cmd == "quit":
                break
            else:
                print("HOLD")
        except Exception as e:
            print("HOLD", type(e).__name__)
