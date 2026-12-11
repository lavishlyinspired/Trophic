#!/usr/bin/env python3
"""Start the API, render the live UI in headless Chrome, save a screenshot."""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
env = dict(os.environ, PYTHONPATH=str(ROOT))
PORT = 8788
OUT = ROOT / "mockup" / "trophic-live.png"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

server = subprocess.Popen(
    [sys.executable, "-m", "trophic.api", "--port", str(PORT)],
    cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
)
try:
    ready = False
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=0.5)
            ready = True
            break
        except Exception:
            time.sleep(0.2)
    if not ready:
        print("server not ready")
        print(server.communicate(timeout=3)[0])
        sys.exit(1)

    cmd = [
        CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--force-device-scale-factor=2", "--window-size=1600,1000",
        f"--screenshot={OUT}", "--virtual-time-budget=10000",
        f"http://127.0.0.1:{PORT}/",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    print("chrome exit:", res.returncode)
    if res.stderr:
        print("\n".join(res.stderr.strip().splitlines()[-3:]))
    print("saved:", OUT)
finally:
    server.terminate()
    try:
        out, _ = server.communicate(timeout=5)
    except Exception:
        server.kill()
        out = ""
    if out:
        print("--- server tail ---")
        print("\n".join(out.strip().splitlines()[-8:]))
