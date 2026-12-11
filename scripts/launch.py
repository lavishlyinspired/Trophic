#!/usr/bin/env python3
"""Start the Trophic API in the background (detached) and open it in Chrome."""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("TROPHIC_PORT", "8788"))
URL = f"http://127.0.0.1:{PORT}/"
HEALTH = URL + "api/health"


def healthy():
    try:
        urllib.request.urlopen(HEALTH, timeout=0.6)
        return True
    except Exception:
        return False


if healthy():
    print(f"Trophic already running at {URL}")
else:
    (ROOT / ".setup").mkdir(exist_ok=True)
    log = open(ROOT / ".setup" / "api.out", "w")
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    subprocess.Popen(
        [sys.executable, "-m", "trophic.api", "--port", str(PORT)],
        cwd=str(ROOT), env=env,
        stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    for _ in range(75):
        if healthy():
            break
        time.sleep(0.2)
    else:
        print("Trophic failed to start. See .setup/api.out")
        sys.exit(1)
    print(f"Trophic started at {URL}")

subprocess.run(["open", "-a", "Google Chrome", URL], check=False)
print(URL)
