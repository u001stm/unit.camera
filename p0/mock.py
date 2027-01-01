from transport import Sony, ST, socket, json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from contextlib import contextmanager


@contextmanager
def provider():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/description":
                b = f"<root><X_ScalarWebAPI_Service><X_ScalarWebAPI_ServiceType>camera</X_ScalarWebAPI_ServiceType><X_ScalarWebAPI_ActionList_URL>{m.action}</X_ScalarWebAPI_ActionList_URL></X_ScalarWebAPI_Service></root>".encode()
            else:
                b = m.image
            self.respond(b, "image/jpeg" if self.path != "/description" else "text/xml")

        def respond(self, b, typ):
            self.send_response(m.status)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            method = req["method"]
            m.calls.append(method)
            answer = dict(id=req["id"], result=m.results.get(method, [[m.postview]]))
            if m.pending and method == "actTakePicture":
                answer = dict(id=req["id"], error=[40403, "pending"])
            self.respond(json.dumps(answer).encode(), "application/json")

    host = "127.0.0.1"
    with HTTPServer((host, 0), Handler) as m, socket.socket(
        socket.AF_INET, socket.SOCK_DGRAM
    ) as udp:
        udp.bind((host, 0))
        udp.settimeout(0.1)
        m.action = "http://%s:%s" % m.server_address
        m.postview = m.action + "/post.jpg"
        m.location = m.action + "/description"
        m.pending = False
        m.calls = []
        m.status = 200
        m.results = dict(
            getApplicationInfo=["mock", "1.0"],
            getVersions=[["1.0"]],
            getMethodTypes=[],
            getAvailableApiList=[
                [
                    "getEvent",
                    "getMethodTypes",
                    "actTakePicture",
                    "awaitTakePicture",
                    "getAvailablePostviewImageSize",
                    "setPostviewImageSize",
                ]
            ],
            getEvent=[None, dict(cameraStatus="IDLE")],
            getAvailablePostviewImageSize=["Original", ["Original", "2M"]],
        )
        done = threading.Event()

        def serve():
            while not done.is_set():
                try:
                    data, peer = udp.recvfrom(8192)
                except TimeoutError:
                    continue
                if ST.encode() in data:
                    udp.sendto(
                        f"HTTP/1.1 200 OK\r\nST: {ST}\r\nLOCATION: {m.location}\r\n\r\n".encode(),
                        peer,
                    )

        t = threading.Thread(target=serve)
        t.start()
        threading.Thread(target=m.serve_forever, args=(0.03,), daemon=True).start()
        try:
            yield m, Sony(host, [m.server_port], udp.getsockname()[1])
        finally:
            done.set()
            t.join()
            m.shutdown()
