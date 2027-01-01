import io, sqlite3, json, time, secrets, hashlib, threading
from pathlib import Path
from PIL import Image, ImageOps, ImageCms, ImageDraw, ImageStat


def check(ok):
    if not ok:
        raise ValueError("HOLD")


def uid():
    return secrets.token_hex(16)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def jpeg(im, **kw):
    out = io.BytesIO()
    im.save(out, "JPEG", quality=96, subsampling=0, **kw)
    return out.getvalue()


def fixture(i, brightness=220):
    im = Image.new("RGB", (1728, 1152), (brightness,) * 3)
    d = ImageDraw.Draw(im)
    for j in range(12):
        d.rectangle(
            (144 * j, 400, 144 * j + 143, 919), fill=((j * 37 + i) % 210, 80, j * 16)
        )
    d.text((55, 90), f"UNIT   /   {i:04}", fill=(80, 80, 80), font_size=132)
    ex = Image.Exif()
    ex[274] = 1
    return jpeg(
        im,
        exif=ex,
        icc_profile=srgb(),
    )


def decode(b):
    check(0 < len(b) <= 32 << 20 and b.endswith(b"\xff\xd9"))
    im = Image.open(io.BytesIO(b), formats=["JPEG"])
    check(im.width * im.height <= 45_000_000 and im.mode == "RGB")
    im.load()
    return im


def profile(b, block, trusted):
    im = decode(b)
    if trusted is not True or not block or im.info.get("icc_profile") != srgb():
        return None
    roi = (300, 20, 800, 70)
    if im.width < 800 or im.height < 70:
        return None
    patch = im.crop(roi)
    lo, hi = map(list, zip(*patch.getextrema()))
    if min(lo) < 190 or max(hi) > 249 or max(hi) - min(lo) > 3:
        return None
    return dict(
        version=1,
        block=block,
        ref=sha(b),
        icc=sha(im.info["icc_profile"]),
        roi=roi,
        gain=linear(242) / linear(ImageStat.Stat(patch).mean[0]),
    )


def linear(x):
    return x / 3294.6 if x <= 10.31475 else ((x / 255 + 0.055) / 1.055) ** 2.4


def encode(x):
    return round(
        255 * (12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055)
    )


def preview(b, p=None, block=None):
    t = time.perf_counter()
    im = decode(b)
    t1 = time.perf_counter()
    icc = im.info.get("icc_profile", b"")
    meta = dict(
        icc=sha(icc) if icc else None,
        exif=sha(im.info["exif"]) if "exif" in im.info else None,
        orientation=im.getexif().get(274),
        dimensions=im.size,
        correction=None,
    )
    im = ImageOps.exif_transpose(im)
    im.thumbnail((1800, 1800))
    meta["reason"] = "missing_recipe" if not p else "unverified_block_or_profile"
    if p and block == p["block"] and p["icc"] == meta["icc"]:
        meta["reason"] = "clipping"
        lut = [encode(linear(i) * p["gain"]) for i in range(256)]
        if all(lut[hi] < 255 for _, hi in im.getextrema()):
            im = im.point(lut * 3)
            meta["correction"] = p
            meta["reason"] = "applied"
    im.info.clear()
    out = jpeg(im, icc_profile=icc)
    return out, dict(
        meta, decode_ms=(t1 - t) * 1000, transform_ms=(time.perf_counter() - t1) * 1000
    )


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma foreign_keys=ON")
        self.db.executescript(Path(__file__).with_name("schema.sql").read_text())
        self.lock = threading.RLock()
        self.q = self.db.execute
        if "light" not in [r[1] for r in self.q("pragma table_info(tickets)")]:
            self.q("alter table tickets add column light TEXT")
        self.generation = uid()
        self.light = None
        self.block = None

    def start(self, row):
        check(type(row) == int and 1 <= row <= 999)
        with self.lock, self.db:
            self.q("update sessions set active=null where active=1")
            s = uid()
            self.q("insert into sessions(id,roster,active) values(?,?,1)", (s, row))
            return s

    def issue(self, s, kind):
        with self.lock, self.db:
            check(
                self.q(
                    "select 1 from sessions where id=? and active=1", (s,)
                ).fetchone()
            )
            i = uid()
            self.q(
                "insert into tickets values(?,?,?,?,?,?)",
                (
                    i,
                    s,
                    self.generation,
                    kind,
                    time.monotonic_ns(),
                    json.dumps([self.light, self.block]),
                ),
            )
            return i, self.generation

    def receive(self, ticket, b):
        i, g = ticket
        arrival = time.monotonic_ns()
        digest = sha(b)
        with self.lock:
            row = self.q(
                "select light from tickets where id=? and generation=?", (i, g)
            ).fetchone()
            check(row and g == self.generation)
            recipe, block = json.loads(row[0] or "[null,null]")
        out, meta = preview(b, recipe, block)
        with self.lock, self.db:
            r = self.q(
                "select * from tickets where id=? and generation=?", (i, g)
            ).fetchone()
            check(r and g == self.generation)
            old = self.q(
                "select id,sha from frames where id=? or sha=?", (i, digest)
            ).fetchone()
            if old:
                check(tuple(old) == (i, digest))
                return False
            event = dict(
                version=1,
                capture_id=i,
                source_id=digest,
                source_session_id=r["sid"],
                transport=r["transport"],
                generation=g,
                arrival_ns=arrival,
                issued_ns=r["issued"],
                capture_time=None,
                mime="image/jpeg",
                bytes=len(b),
                sha256=digest,
                original_id=None,
                **meta,
            )
            self.q(
                "insert into frames values(?,?,?,?,?)",
                (i, digest, b, out, json.dumps(event)),
            )
            check(
                sha(self.q("select source from frames where id=?", (i,)).fetchone()[0])
                == digest
            )
            return True

    def gallery(self, s):
        with self.lock:
            row = self.q(
                "select choice,confirmed from sessions where id=?", (s,)
            ).fetchone()
            check(row)
            return dict(
                frames=[
                    r[0]
                    for r in self.q(
                        "select id from tickets join frames using(id) where sid=? order by tickets.rowid",
                        (s,),
                    )
                ],
                choice=json.loads(row[0] or "null"),
                confirmed=row[1],
            )

    def choose(self, s, ids, main):
        with self.lock, self.db:
            gal = self.gallery(s)
            check(
                not gal["confirmed"]
                and type(ids) == list
                and len(ids) == len(set(ids)) == 3
                and main in ids
                and set(ids) <= set(gal["frames"])
            )
            self.q(
                "update sessions set choice=? where id=?",
                (json.dumps(dict(ids=ids, main=main)), s),
            )
            self.q("delete from jobs where sid=?", (s,))
            for i in ids:
                self.q(
                    "insert into jobs(id,sid,source_sha) select id,?,sha from frames where id=?",
                    (s, i),
                )

    def confirm(self, s):
        with self.lock, self.db:
            check(self.gallery(s)["choice"])
            self.q("update sessions set confirmed=1 where id=?", (s,))


def srgb():
    # Freeze LittleCMS profile creation date for repeatable generated fixtures.
    raw = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    return raw[:24] + bytes.fromhex("07e8 0001 0001 0000 0000 0000") + raw[36:]
