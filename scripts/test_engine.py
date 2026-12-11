#!/usr/bin/env python3
"""Smoke-test the full engine at the demo operating point (energy, 0.7)."""
import sys
import time
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from trophic.engine import FoodWeb

MODE, THR = "energy", 0.7
web = FoodWeb()

t0 = time.time()
rank = web.keystone_ranking(mode=MODE, thr=THR, top=8)
print(f"keystone ranking: {time.time()-t0:.2f}s")
for r in rank:
    print(f"  {r['collapse']:3}  {r['name']}  ({r['role']})")

target = rank[0]["id"]
print(f"\n=== removing {web.name[target]} (energy thr={THR}) ===")
stages, alive = web.cascade(target, mode=MODE, thr=THR)
print(f"lost={sum(len(s) for s in stages)} stages={len(stages)}")
for i, stage in enumerate(stages):
    names = [web.name[s] for s in stage]
    print(f"  stage {i+1}: {len(names)}  {', '.join(names[:6])}{' …' if len(names) > 6 else ''}")

t0 = time.time()
inv = web.protect_one(target, mode=MODE, thr=THR)
print(f"\nprotect-one: {time.time()-t0:.2f}s  baseline={inv['baseline']}")
for p in inv["protectors"][:6]:
    print(f"  keep {p['name']:28} saves {p['saved']:3}  (remaining {p['remaining']})")

t0 = time.time()
res = web.minimal_restoration(target, mode=MODE, thr=THR)
print(f"\nminimal restoration: {time.time()-t0:.2f}s  remaining={res['remaining']}")
for p in res["set"]:
    print(f"  restore {p['name']:28} -> remaining {p['remaining']} (saved {p['saved']})")

t0 = time.time()
mc = web.monte_carlo(target, samples=200, mode=MODE, thr=THR)
print(f"\nmonte carlo 200: {time.time()-t0:.2f}s  {mc['dist']}")
for f in mc["fragility"][:6]:
    print(f"  {f['prob']*100:5.1f}%  {f['name']}  ({f['role']})")
