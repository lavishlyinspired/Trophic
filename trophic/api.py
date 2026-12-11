#!/usr/bin/env python3
"""Trophic API — stdlib HTTP server, no dependencies.

Endpoints
  GET  /api/graph                         graph + layout + Relate status
  GET  /api/keystones?mode&threshold&top  keystone ranking
  POST /api/cascade                       forward cascade (Cypher via Relate)
  POST /api/inverse                       protect-one + minimal restoration
  POST /api/uncertainty                   Monte Carlo over link confidence
  GET  /api/health                        status

Run:  PYTHONPATH=. python3 -m trophic.api --port 8788
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from trophic.engine import FoodWeb          # noqa: E402
from trophic.relate_store import RelateStore  # noqa: E402

GRAPH_PATH = ROOT / "data" / "graph.json"
STORE_PATH = ROOT / "data" / "florida-bay.rl"
WEB = ROOT / "web"

web = FoodWeb(GRAPH_PATH)
store = RelateStore(STORE_PATH) if STORE_PATH.exists() else None

RELATE_INFO = None
if store:
    try:
        RELATE_INFO = store.info()
    except Exception as exc:  # pragma: no cover - startup diagnostics
        RELATE_INFO = {"ready": False, "error": str(exc)}

RANK_CACHE: dict = {}
MC_CACHE: dict = {}


def keystones(mode: str, thr: float, top: int = 15):
    key = (mode, round(thr, 2), top)
    if key not in RANK_CACHE:
        RANK_CACHE[key] = web.keystone_ranking(mode=mode, thr=thr, top=top)
    return RANK_CACHE[key]


def cascade_payload(removed, mode: str, thr: float):
    if store:
        res = store.cascade(removed, mode, thr)
        cypher = res.pop("queries", [])
        engine = "relate"
    else:
        stages, alive = web.cascade(removed, mode, thr)
        built = []
        for i, stage in enumerate(stages):
            built.append({
                "stage": i + 1,
                "ids": stage,
                "names": [web.name[s] for s in stage],
                "count": len(stage),
            })
        extinct = sorted({s for st in stages for s in st})
        res = {"stages": built, "extinct": extinct,
               "collapse": sum(len(s) for s in stages)}
        cypher = []
        engine = "python"

    res.update({
        "removed": removed,
        "mode": mode,
        "threshold": thr,
        "stageCount": len(res["stages"]),
        "engine": engine,
        "cypher": cypher,
    })
    return res


class Handler(BaseHTTPRequestHandler):
    server_version = "Trophic/0.1"

    # ── helpers ──────────────────────────────────────────────
    def _json(self, obj, status=200):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path: Path):
        if not path.exists():
            self._json({"error": f"not found: {path.name}"}, 404)
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype in ("application/javascript", "application/json") else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length", 0))
        if not n:
            return {}
        return json.loads(self.rfile.read(n) or b"{}")

    def _params(self):
        qs = parse_qs(urlparse(self.path).query)
        return {
            "mode": qs.get("mode", ["energy"])[0],
            "threshold": float(qs.get("threshold", ["0.7"])[0]),
            "top": int(qs.get("top", ["15"])[0]),
        }

    def log_message(self, fmt, *args):  # quieter, useful in the demo
        sys.stderr.write("  api  " + (fmt % args) + "\n")

    # ── GET ──────────────────────────────────────────────────
    def do_GET(self):
        url = urlparse(self.path)
        path = url.path
        try:
            if path in ("/", "/index.html"):
                return self._file(WEB / "index.html")
            if path == "/app.js":
                return self._file(WEB / "app.js")
            if path == "/style.css":
                return self._file(WEB / "style.css")
            if path == "/api/health":
                return self._json({
                    "ok": True,
                    "store": RELATE_INFO,
                    "species": web.n,
                    "edges": len(web.edges),
                })
            if path == "/api/graph":
                graph = json.loads(GRAPH_PATH.read_text())
                graph["relate"] = RELATE_INFO
                graph["defaults"] = {"mode": "energy", "threshold": 0.7}
                return self._json(graph)
            if path == "/api/keystones":
                p = self._params()
                return self._json({
                    "mode": p["mode"], "threshold": p["threshold"],
                    "ranking": keystones(p["mode"], p["threshold"], p["top"]),
                    "engine": "python",
                })
            return self._json({"error": "not found"}, 404)
        except Exception as exc:
            return self._json({"error": str(exc)}, 500)

    # ── POST ─────────────────────────────────────────────────
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
            mode = body.get("mode", "energy")
            thr = float(body.get("threshold", 0.7))
            removed = body.get("removed")

            if path == "/api/cascade":
                if removed is None:
                    return self._json({"error": "removed is required"}, 400)
                return self._json(cascade_payload(removed, mode, thr))

            if path == "/api/inverse":
                if removed is None:
                    return self._json({"error": "removed is required"}, 400)
                protect = web.protect_one(removed, mode, thr)
                restore = web.minimal_restoration(removed, mode, thr)
                return self._json({
                    "removed": removed, "mode": mode, "threshold": thr,
                    "baseline": protect["baseline"],
                    "protectors": protect["protectors"],
                    "restoration": restore,
                    "engine": "python",
                })

            if path == "/api/uncertainty":
                if removed is None:
                    return self._json({"error": "removed is required"}, 400)
                samples = max(20, min(int(body.get("samples", 400)), 1200))
                key = (removed, mode, round(thr, 2), samples)
                if key not in MC_CACHE:
                    MC_CACHE[key] = web.monte_carlo(
                        removed, samples=samples, mode=mode, thr=thr)
                res = dict(MC_CACHE[key])
                res["certain"] = [f for f in res["fragility"] if f["prob"] >= 0.999]
                res["uncertain"] = [f for f in res["fragility"] if f["prob"] < 0.999]
                res.update({"removed": removed, "mode": mode, "threshold": thr})
                return self._json(res)

            return self._json({"error": "not found"}, 404)
        except Exception as exc:
            return self._json({"error": str(exc)}, 500)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8788)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()

    print(f"Trophic  ·  {web.n} species, {len(web.edges)} edges")
    if RELATE_INFO and RELATE_INFO.get("ready"):
        print(f"Relate   ·  {RELATE_INFO['path']}  "
              f"({RELATE_INFO['nodes']} nodes, {RELATE_INFO['edges']} rels)")
    else:
        print("Relate   ·  store missing — forward cascade falls back to Python")
    print(f"Open     ·  http://{args.host}:{args.port}\n")

    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
