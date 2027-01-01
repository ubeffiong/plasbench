#!/usr/bin/env python3
"""The Evidence atlas in a REAL browser (test/atlas_browser.mjs): linked highlighting, the tool filter, Clear, Compact, the URL hash, the SVG and CSV exports with their
version stamp, no script error, no network request, and no sideways scroll on a phone. Needs Node 22+ and Chrome or Edge, so it only runs when asked: PLASBENCH_BROWSER_TESTS=1.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "test"))


def page(results):
    import report_atlas as atlas
    shell = ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>Atlas</title><style>body{font-family:system-ui,sans-serif;margin:0;padding:12px}</style></head>"
             "<body><nav><a href='#recommendations'>Recommendations</a></nav><section id='recommendations'><h2>Recommendations</h2></section></body></html>")
    return atlas.inject(shell, str(results))


def main():
    if os.environ.get("PLASBENCH_BROWSER_TESTS") != "1":
        print("  n/a   set PLASBENCH_BROWSER_TESTS=1 to run the real-browser checks of the Evidence atlas (needs Node 22+ and Chrome or Edge)")
        print("ALL ATLAS BROWSER TESTS PASSED (not run)")
        return 0
    from plasbench import appwindow
    import report_atlas  # noqa: F401  (registers the cards that build_run reads)
    from atlas_fixture import build_run
    node, (browser, _wsl) = shutil.which("node"), appwindow.find_browser()
    if not node or not browser:
        print(f"  n/a   node or a Chromium browser was not found (node={node}, browser={browser})")
        return 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        results = tmp / "results"
        results.mkdir()
        build_run(str(results), n=6)
        html = tmp / "atlas.html"
        html.write_text(page(results), encoding="utf-8")
        port = 9351
        chrome = subprocess.Popen([browser, "--headless=new", "--disable-gpu", f"--remote-debugging-port={port}", f"--user-data-dir={tmp / 'profile'}", "--no-first-run", "--disable-sync", "--no-default-browser-check",
                                   "--remote-allow-origins=*", "--window-size=1400,1800", html.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1).read()
                    break
                except OSError:
                    time.sleep(0.5)
            done = subprocess.run([node, str(ROOT / "test" / "atlas_browser.mjs"), html.as_uri(), str(port), str(tmp / "atlas.png")], capture_output=True, text=True, timeout=180)
            print(done.stdout)
            if done.returncode != 0:
                print(done.stderr[-800:])
            ok = done.returncode == 0
        finally:
            chrome.terminate()
            try:
                chrome.wait(15)
            except subprocess.TimeoutExpired:
                chrome.kill()
    print("ALL ATLAS BROWSER TESTS PASSED" if ok else "ATLAS BROWSER TESTS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
