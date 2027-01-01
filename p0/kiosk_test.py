"""Exercise student handover in the same browser and operator CLI in a clean cwd."""

from playwright.sync_api import sync_playwright
from pathlib import Path
import subprocess, sys, os, tempfile, json

with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
    child = subprocess.Popen(
        [sys.executable, "-u", str(Path("app.py").resolve())],
        text=True,
        cwd=d,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        child.stdout.readline()
        child.stdout.readline()

        def send(text):
            print(text, file=child.stdin, flush=True)
            return child.stdout.readline().strip()

        browser = p.chromium.launch(executable_path=os.getenv("CHROME"))
        page = browser.new_page()
        assert send("new 1") == "Session 1"
        ids = [send("shoot") for _ in range(4)]
        url = send("show 1")
        page.goto(url)
        page.locator("article").nth(3).wait_for(timeout=5000)
        assert send("new 2") == "Session 2"
        second = send("shoot")
        for j in range(3):
            page.locator("article").nth(j).locator("button").first.click()
        page.locator("article").first.locator("button").last.click()
        page.locator("#save").click()
        page.get_by_text("Сохранено").wait_for(timeout=3000)
        print("confirm 1", file=child.stdin, flush=True)
        page.goto(send("show 2"))
        page.wait_for_function(
            "id=>typeof cards!=='undefined' && cards.has(id)", arg=second, timeout=5000
        )
        assert page.locator("article").count() == 1
        assert page.evaluate("ids=>ids.every(i=>!cards.has(i))", ids)
        assert page.evaluate("()=>!location.hash && !localStorage.length")
        page.goto(url)
        page.get_by_text("Сеанс закрыт").wait_for(timeout=5000)
        assert page.locator("article").count() == 0
        output = send("draft 1")
        draft = json.loads((Path(d) / output).read_text())
        assert (
            draft["portrait"]["main"] == ids[0]
            and len(draft["receipts"]) == 4
            and not draft["submitted"]
        )
        print("PASS CLI browser handover, revoked URL, 3/1 and 4 mock receipts")
        browser.close()
    finally:
        print("quit", file=child.stdin, flush=True)
        child.wait(timeout=5)
