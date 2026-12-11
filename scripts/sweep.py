#!/usr/bin/env python3
"""Threshold sweep: where does the Florida Bay web actually cascade?"""
import sys
from trophic.engine import FoodWeb

web = FoodWeb()
print(f"{web.n} species, {len(web.edges)} edges\n")

for mode in ("obligate", "energy"):
    thresholds = [0.5] if mode == "obligate" else [0.5, 0.6, 0.7, 0.8, 0.9]
    for thr in thresholds:
        rows = web.keystone_ranking(mode=mode, thr=thr, top=8)
        nonzero = [r for r in rows if r["collapse"] > 0]
        print(f"{mode:9} thr={thr:.1f}  top:", end=" ")
        print(", ".join(f"{r['name'][:22]}({r['collapse']})" for r in nonzero[:6]) or "none > 0")
    print()

# find the single removal with the largest collapse across energy thresholds
best = None
for thr in (0.5, 0.6, 0.7, 0.8, 0.9):
    for r in web.keystone_ranking(mode="energy", thr=thr):
        if best is None or r["collapse"] > best[2]:
            best = (r["id"], r["name"], r["collapse"], thr)
print("max collapse:", best)
