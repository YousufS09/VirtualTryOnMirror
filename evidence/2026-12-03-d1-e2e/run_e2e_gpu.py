"""End-to-end run of the real app in headless Chrome, with the TEST-ONLY fixture camera.

Starts the mirror service with MIRROR_FIXTURE_IMAGE (public-domain NASA photo, tests/fixtures), opens the
printed link in headless Chrome (throwaway profile, deleted afterwards), presses Start, waits, takes a
screenshot, reads the status text, presses End & delete, reads the outcome and takes a second screenshot.
Driven through the Chrome DevTools Protocol. No webcam, no real person.

Run from the repo root:
    backend/.venv/Scripts/python.exe evidence/2026-12-03-d1-e2e/run_e2e.py
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "gpu-run"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT_DEVTOOLS = 9333
FIXTURE = ROOT / "tests" / "fixtures" / "nasa_chari_full_length.jpg"


class Cdp:
    def __init__(self, ws_url):
        self.ws = connect(ws_url, max_size=None, open_timeout=10)
        self.n = 0

    def call(self, method, **params):
        self.n += 1
        mid = self.n
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv(timeout=30))
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    def shot(self, name):
        data = self.call("Page.captureScreenshot", format="png")["data"]
        (OUT / name).write_bytes(base64.b64decode(data))


def chrome_memory_mb(profile):
    """B-8: sum working set and private memory of every Chrome process using this run's profile."""
    ps = ("$p = Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
          f"Where-Object {{ $_.CommandLine -like '*{Path(profile).name}*' }}; "
          "$ids = @($p | ForEach-Object { $_.ProcessId }); "
          "$g = Get-Process -Id $ids -ErrorAction SilentlyContinue; "
          "@{n=$g.Count; ws=($g | Measure-Object WorkingSet64 -Sum).Sum; pv=($g | Measure-Object PrivateMemorySize64 -Sum).Sum} | ConvertTo-Json")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    d = json.loads(out)
    return {"processes": d["n"], "working_set_mb": round(d["ws"] / 2**20, 1), "private_mb": round(d["pv"] / 2**20, 1)}


def main():
    env = dict(os.environ, PYTHONUNBUFFERED="1", MIRROR_FIXTURE_IMAGE=str(FIXTURE))
    svc = subprocess.Popen([str(ROOT / "backend" / ".venv" / "Scripts" / "python.exe"), "-m", "mirror_service.app"],
                           cwd=ROOT / "backend", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    url = None
    t_end = time.time() + 60
    while time.time() < t_end and url is None:
        line = svc.stdout.readline()
        m = re.search(r"(http://127\.0\.0\.1:\d+/#t=[A-Za-z0-9_-]+)", line or "")
        if m:
            url = m.group(1)
    if not url:
        svc.kill()
        sys.exit("service did not print its link")
    profile = tempfile.mkdtemp(prefix="vtom-e2e-chrome-")
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT_DEVTOOLS}",
                               f"--user-data-dir={profile}", "--window-size=1280,760", "--no-first-run",
                               "--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = {}
    try:
        targets = None
        for _ in range(50):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT_DEVTOOLS}/json/list", timeout=2))
                if any(t.get("type") == "page" for t in targets):
                    break
            except OSError:
                time.sleep(0.2)
        page = next(t for t in targets if t.get("type") == "page")
        cdp = Cdp(page["webSocketDebuggerUrl"])
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Page.navigate", url=url)
        time.sleep(3)
        report["notice_visible"] = cdp.js("!document.getElementById('notice').hidden")
        report["start_enabled"] = cdp.js("!document.getElementById('start').disabled")
        report["url_has_token_after_load"] = cdp.js("location.hash.includes('t=')")
        cdp.shot("01-attract.png")
        cdp.js("document.getElementById('start').click()")
        time.sleep(10)  # model already warm; let the fit and cloth settle
        report["session_bar_visible"] = cdp.js("!document.getElementById('session-bar').hidden")
        report["status_text"] = cdp.js("document.getElementById('status').textContent")
        report["hint_text"] = cdp.js("document.getElementById('hint').textContent")
        cdp.shot("02-session.png")
        # contrasting fabrics so the garment is visible on the white spacesuit
        cdp.js("document.querySelectorAll('#swatches .swatch')[2].click()")
        time.sleep(4)
        report["fabric_red_label"] = cdp.js("document.querySelectorAll('#swatches .swatch')[2].title")
        cdp.shot("02b-session-men-red.png")
        cdp.js("document.getElementById('cut-women').click()")
        time.sleep(1)
        cdp.js("document.querySelectorAll('#swatches .swatch')[1].click()")
        time.sleep(5)
        report["fabric_women_label"] = cdp.js("document.querySelectorAll('#swatches .swatch')[1].title")
        report["status_text_late"] = cdp.js("document.getElementById('status').textContent")
        report["chrome_memory_in_session"] = chrome_memory_mb(profile)
        cdp.shot("02c-session-women.png")
        # jewellery (Phase D): all three pieces, gold then silver
        for piece in ("necklace", "earrings", "bracelet"):
            cdp.js(f"document.getElementById('jewel-{piece}').click()")
        time.sleep(5)
        report["jewellery_pressed"] = cdp.js("[...document.querySelectorAll('#jewels [aria-pressed]')].map(b => b.id + '=' + b.getAttribute('aria-pressed')).join(',')")
        report["status_text_jewellery"] = cdp.js("document.getElementById('status').textContent")
        cdp.shot("02d-jewellery-gold.png")
        cdp.js("document.getElementById('jewel-metal').click()")
        time.sleep(2)
        report["metal_label"] = cdp.js("document.getElementById('jewel-metal').textContent")
        cdp.shot("02e-jewellery-silver.png")
        t_click = time.perf_counter()
        cdp.js("document.getElementById('end').click()")
        for _ in range(60):  # poll the outcome text for up to 6 s
            if cdp.js("document.getElementById('result').textContent"):
                break
            time.sleep(0.1)
        report["end_to_outcome_s"] = round(time.perf_counter() - t_click, 2)
        time.sleep(0.5)
        report["result_text"] = cdp.js("document.getElementById('result').textContent")
        report["notice_back"] = cdp.js("!document.getElementById('notice').hidden")
        report["local_storage_len"] = cdp.js("localStorage.length")
        report["session_storage_len"] = cdp.js("sessionStorage.length")
        cdp.shot("03-ended.png")
    finally:
        chrome.terminate()
        try:
            chrome.wait(timeout=10)
        except subprocess.TimeoutExpired:
            chrome.kill()
        svc.terminate()
        try:
            svc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            svc.kill()
        shutil.rmtree(profile, ignore_errors=True)
    (OUT / "e2e-report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
