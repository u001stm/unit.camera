from core import check, sha, Path, threading, time, json
import socket, ipaddress, http.client, re
from urllib.parse import urlsplit
from defusedxml.ElementTree import fromstring
from typing import Protocol


class CaptureTransport(Protocol):
    kind: str

    def connect(self, consent: bool): ...
    def capture(self) -> bytes: ...
    def disconnect(self): ...


class PC:
    """One explicit, completed companion file per operator decision."""

    kind = "pc-manual"

    def __init__(self, folder, name, digest):
        check(not Path(folder).is_symlink())
        self.folder = Path(folder).resolve(strict=True)
        self.name = name
        self.digest = digest
        self.online = False

    def connect(self, consent):
        check(consent and re.fullmatch(r"[a-zA-Z0-9_-]{1,80}\.jpe?g", self.name, re.I))
        self.online = True

    def capture(self):
        p = self.folder / self.name
        check(
            self.online
            and not p.is_symlink()
            and p.resolve().parent == self.folder
            and p.is_file()
        )
        with p.open("rb") as f:
            b = f.read((32 << 20) + 1)
        check(len(b) <= 32 << 20 and sha(b) == self.digest)
        return b

    def disconnect(self):
        self.online = False


ST = "urn:schemas-sony-com:service:ScalarWebAPI:1"


class Sony:
    kind = "sony-postview"

    def __init__(self, ip, ports, test_port=None):
        a = ipaddress.IPv4Address(ip)
        check(
            (test_port and ip == "127.0.0.1")
            or (
                not test_port
                and any(
                    a in ipaddress.ip_network(n)
                    for n in ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]
                )
            )
        )
        self.ip = ip
        self.ports = set(ports)
        self.target = (ip, test_port) if test_port else ("239.255.255.250", 1900)
        self.stop = threading.Event()
        self.stop.set()
        self.lock = threading.RLock()
        self.seq = 0
        self.api = set()

    def validate(self, url):
        check(
            isinstance(url, str)
            and 0 < len(url) < 2048
            and re.fullmatch(r"[!-~]+", url)
            and not any(c in url for c in "@#\\")
        )
        u = urlsplit(url)
        port = u.port if u.port is not None else 80
        check(
            u.scheme == "http"
            and u.hostname == self.ip
            and port in self.ports
            and u.netloc in (self.ip, f"{self.ip}:{port}")
            and u.path.startswith("/")
            and not u.path.startswith("//")
            and ".." not in u.path
        )
        return port, u.path + ("?" + u.query if u.query else "")

    def request(self, url, payload=None, image=False):
        check(not self.stop.is_set())
        port, path = self.validate(url)
        con = http.client.HTTPConnection(self.ip, port, timeout=3)
        con.connect()
        # HTTP/1.0 detaches the socket from the connection during getresponse.
        sock = con.sock

        def abort():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = threading.Timer(8, abort)
        try:
            timer.start()
            con.request(
                "POST" if payload else "GET",
                path,
                json.dumps(payload) if payload else None,
                {"Content-Type": "application/json"} if payload else {},
            )
            r = con.getresponse()
            check(
                r.status == 200
                and (not image or r.headers.get_content_type() == "image/jpeg")
            )
            limit = 32 << 20 if image else 256 << 10
            b = r.read(limit + 1)
            check(
                0 < len(b) <= limit
                and not self.stop.is_set()
                and (
                    r.getheader("Content-Length") is None
                    or len(b) == int(r.getheader("Content-Length"))
                )
            )
            return b
        finally:
            timer.cancel()
            con.close()

    def discover(self):
        check(not self.stop.is_set())
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            sock.sendto(
                (
                    'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: '
                    + ST
                    + "\r\n\r\n"
                ).encode(),
                self.target,
            )
            end = time.monotonic() + 3
            while time.monotonic() < end and not self.stop.is_set():
                sock.settimeout(max(0.01, end - time.monotonic()))
                packet, peer = sock.recvfrom(8192)
                if peer[0] != self.ip:
                    continue
                lines = packet.decode("ascii").split("\r\n")
                if not lines[0].startswith("HTTP/1.1 200 "):
                    continue

                def one(k):
                    values = [
                        x.partition(":")[2].strip()
                        for x in lines
                        if x.partition(":")[0].lower() == k
                    ]
                    check(len(values) == 1)
                    return values[0]

                if one("st") != ST:
                    continue
                root = fromstring(self.request(one("location")), forbid_dtd=True)
                urls = [
                    x.findtext("{*}X_ScalarWebAPI_ActionList_URL")
                    for x in root.iterfind(".//{*}X_ScalarWebAPI_Service")
                    if x.findtext("{*}X_ScalarWebAPI_ServiceType") == "camera"
                ]
                check(len(urls) == 1 and "?" not in urls[0])
                url = urls[0].rstrip("/") + "/camera"
                self.validate(url)
                return url
            raise TimeoutError

    def rpc(self, method, params=None):
        with self.lock:
            self.seq += 1
            r = json.loads(
                self.request(
                    self.url,
                    dict(
                        method=method, params=params or [], id=self.seq, version="1.0"
                    ),
                )
            )
            check(r["id"] == self.seq)
            if "error" in r:
                if (
                    method in ("actTakePicture", "awaitTakePicture")
                    and r["error"][0] == 40403
                ):
                    return None
                raise ValueError("camera refused")
            check(type(r["result"]) == list)
            return r["result"]

    def connect(self, consent):
        with self.lock:
            check(consent is True)
            self.stop.clear()
            try:
                self.url = self.discover()
                self.info = {
                    m: self.rpc(m)
                    for m in [
                        "getApplicationInfo",
                        "getVersions",
                        "getAvailableApiList",
                    ]
                }
                self.api = set(self.info["getAvailableApiList"][0])
                if "getMethodTypes" in self.api:
                    self.info["methods"] = self.rpc("getMethodTypes", [""])
                if "startRecMode" in self.api and "actTakePicture" not in self.api:
                    self.rpc("startRecMode")
                    self.api = set(self.rpc("getAvailableApiList")[0])
                if "getAvailablePostviewImageSize" in self.api:
                    sizes = self.rpc("getAvailablePostviewImageSize")
                    self.info["sizes"] = sizes
                    if (
                        sizes[0] != "2M"
                        and "2M" in sizes[1]
                        and "setPostviewImageSize" in self.api
                    ):
                        self.rpc("setPostviewImageSize", ["2M"])
                return self.info
            except Exception:
                self.disconnect()
                raise

    def observe(self):
        check("getEvent" in self.api)
        events = self.rpc("getEvent", [False])
        for e in events:
            if isinstance(e, dict) and e.get("type") == "availableApiList":
                self.api = set(e["names"])
        return events

    def capture(self):
        with self.lock:
            for i in range(5):
                events = self.observe()
                if any(
                    isinstance(e, dict) and e.get("cameraStatus") == "IDLE"
                    for e in events
                ):
                    break
                check(not self.stop.wait(0.1 * 2**i))
            else:
                raise TimeoutError
            check("actTakePicture" in self.api)
            result = self.rpc("actTakePicture")
            for i in range(4):
                if result is not None:
                    break
                check("awaitTakePicture" in self.api and not self.stop.wait(0.1 * 2**i))
                result = self.rpc("awaitTakePicture")
            check(result and len(result[0]) == 1)
            return self.request(result[0][0], image=True)

    def disconnect(self):
        self.stop.set()
        self.api = set()
