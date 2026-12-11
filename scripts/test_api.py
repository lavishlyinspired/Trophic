#!/usr/bin/env python3
"""Smoke-test the Trophic API (run alongside a server on :8788)."""
import json
import os
import urllib.request

BASE = os.environ.get("TROPHIC_TEST_URL", "http://127.0.0.1:8788")


def get(path):
    return json.load(urllib.request.urlopen(BASE + path))


def post(path, obj):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(obj).encode(),
        headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


h = get("/api/health")
print("health:", h["store"])

c = post("/api/cascade", {"removed": 7, "mode": "energy", "threshold": 0.7})
print("cascade:", c["engine"], "collapse", c["collapse"],
      "stages", [s["count"] for s in c["stages"]],
      "cypher_queries", len(c["cypher"]))
print("  stage1:", c["stages"][0]["names"] if c["stages"] else [])

i = post("/api/inverse", {"removed": 7, "mode": "energy", "threshold": 0.7})
print("inverse: baseline", i["baseline"])
print("  protect:", [(p["name"], p["saved"]) for p in i["protectors"][:4]])
print("  restore:", [(p["name"], p["remaining"]) for p in i["restoration"]["set"]])

k = get("/api/keystones?mode=energy&threshold=0.7&top=5")
print("keystones:", [(r["name"], r["collapse"]) for r in k["ranking"]])

c2 = post("/api/cascade", {"removed": 7, "mode": "obligate", "threshold": 0.7})
print("obligate contrast: collapse", c2["collapse"], "stages", len(c2["stages"]))
k2 = get("/api/keystones?mode=obligate&threshold=0.7&top=3")
print("  obligate keystones:", [(r["name"], r["collapse"]) for r in k2["ranking"]])

u = post("/api/uncertainty", {"removed": 7, "mode": "energy",
                              "threshold": 0.7, "samples": 200})
print("uncertainty:", u["dist"],
      "| certain", len(u["certain"]), "uncertain", len(u["uncertain"]))
