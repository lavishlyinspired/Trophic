#!/usr/bin/env python3
"""Start the API, run the smoke test, shut it down — all in one process tree."""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


PORT = free_port()
env = dict(os.environ, PYTHONPATH=str(ROOT),
           TROPHIC_TEST_URL=f"http://127.0.0.1:{PORT}")

server = subprocess.Popen(
    [sys.executable, "-m", "trophic.api", "--port", str(PORT)],
    cwd=str(ROOT), env=env,
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
)

try:
    ready = False
    for _ in range(75):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=0.5)
            ready = True
            break
        except Exception:
            time.sleep(0.2)
    if not ready:
        print("server did not become ready")
        server.terminate()
        out, _ = server.communicate(timeout=5)
        print(out)
        sys.exit(1)

    code = subprocess.run(
        [sys.executable, "scripts/test_api.py"], cwd=str(ROOT), env=env
    ).returncode
finally:
    server.terminate()
    try:
        out, _ = server.communicate(timeout=5)
    except Exception:
        server.kill()
        out = ""
    if out:
        print("\n--- server log (tail) ---")
        print("\n".join(out.strip().splitlines()[-8:]))

sys.exit(code)
