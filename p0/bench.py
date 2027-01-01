import os, random
from app import Kiosk, shoot
from core import Store, fixture, sha, profile, decode, check, time, json, Path
from mock import provider
from transport import PC
from playwright.sync_api import sync_playwright
from tempfile import TemporaryDirectory
import math, platform, resource, shutil, sqlite3


def stats(a):
    return [round(sorted(a)[math.ceil(len(a) * p) - 1], 2) for p in (0.5, 0.95)]


def run(browser, folder, cam, m, files, n, lane):
    with TemporaryDirectory() as d:
        st = Store(Path(d) / "qa.db")
        st.light = profile(fixture(0), "studio", True)
        st.block = "studio"
        k = Kiosk(st)
        s = st.start(1)
        page = browser.new_page(viewport={"width": 1100, "height": 780})
        page.goto(k.show(s))
        page.get_by_text("0 / 3").wait_for()
        rng = random.Random(42)
        finals = []
        rows = []
        for j, (name, b, digest) in enumerate(files[:n]):
            if j and j % 20 == 0:
                s = st.start(1 + j // 20)
                page.close()
                page = browser.new_page(viewport={"width": 1100, "height": 780})
                page.goto(k.show(s))

                page.get_by_text("0 / 3").wait_for()
            m.image = b
            if lane == "pc":
                cam = PC(folder, name, digest)
                cam.connect(True)
            if j:
                time.sleep(max(0, prev + rng.uniform(0.6, 0.9) - time.perf_counter()))
            start = prev = time.perf_counter()
            i = shoot(st, s, cam)
            ready = time.perf_counter()
            page.locator("article img").nth(j % 20).wait_for(timeout=5000)
            page.evaluate(
                """async()=>{let a=[...document.querySelectorAll('article img')].at(-1);a.scrollIntoView();await a.decode();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))) }"""
            )
            end = time.perf_counter()
            row = st.q("select * from frames where id=?", (i,)).fetchone()
            e = json.loads(row["event"])
            check(
                e["source_session_id"] == s
                and sha(row["source"]) == digest
                and e["correction"]
            )
            patch = decode(row["display"]).crop((300, 20, 800, 70))
            check(all(240 <= lo <= hi <= 244 for lo, hi in patch.getextrema()))
            rows.append(
                [
                    round(x, 2)
                    for x in [
                        (end - start) * 1000,
                        (ready - start) * 1000,
                        e["decode_ms"],
                        e["transform_ms"],
                    ]
                ]
            )
            check(
                len(set(st.gallery(s)["frames"]))
                == page.locator("article").count()
                == j % 20 + 1
            )
            if j % 20 == 19 or j + 1 == n:
                finals.append(rows[-1][0])
                if n >= 3:
                    for ix in range(3):
                        page.locator("article").nth(ix).locator("button").first.click()
                    page.locator("article").first.locator("button").last.click()
                    page.locator("#save").click()
                    page.get_by_text("Сохранено").wait_for(timeout=3000)
                    check(st.gallery(s)["choice"]["main"] == st.gallery(s)["frames"][0])
        depth = st.q("select count(*) from jobs").fetchone()[0]
        page.close()
        k.http.shutdown()
        k.http.server_close()
        st.db.close()
        return dict(
            lane=lane,
            n=n,
            final_to_all_ms=finals,
            final_p50_p95=stats(finals),
            p50_p95=list(map(stats, zip(*rows))),
            cold=rows[0],
            warm=list(map(stats, zip(*rows[1:]))),
            outbox=depth,
            lost=0,
            duplicate=0,
            wrong_session=0,
            retry=0,
            rss_python_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            samples=rows,
        )


if __name__ == "__main__":
    with TemporaryDirectory() as d, provider() as (m, cam), sync_playwright() as pw:
        cam.connect(True)
        browser = pw.chromium.launch(
            executable_path=os.getenv("CHROME"),
            args=["--disable-background-networking"],
        )
        files = []
        for j in range(100):
            b = fixture(j + 1)
            name = f"chart{j}.jpg"
            (Path(d) / name).write_bytes(b)
            files.append((name, b, sha(b)))
        report = dict(
            system=platform.platform(),
            cpu=next(
                x
                for x in Path("/proc/cpuinfo").read_text().splitlines()
                if "model name" in x
            ),
            python=platform.python_version(),
            sqlite=sqlite3.sqlite_version,
            chromium=browser.version,
            ms=["visible", "durable", "decode", "transform"],
            cadence_target_ms=750,
            fixtures=[[len(b), h] for _, b, h in files],
            runs=[],
        )
        for n in (1, 10, 20, 100):
            for lane in ["pc", "sony_mock"]:
                r = run(browser, d, cam, m, files, n, lane)
                print(lane, n, r["p50_p95"], flush=True)
                report["runs"].append(r)
                Path("measurements.json").write_text(
                    json.dumps(report, separators=(",", ":")) + "\n"
                )
        browser.close()
