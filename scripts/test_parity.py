#!/usr/bin/env python3
"""Parity: the Python engine and the Relate/Cypher cascade must agree.

This is the model card's core claim made executable. It loads the same graph
twice — once through engine.py, once through the persistent .rl store — and
asserts that every stage contains exactly the same species.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from trophic.engine import FoodWeb          # noqa: E402
from trophic.relate_store import RelateStore  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
STORE = ROOT / "trophic" / "data" / "florida-bay.rl"

web = FoodWeb()
store = RelateStore(STORE)

# a producer, a detritus node, a consumer, a small cascade, a tiny one, and a zero
CASES = [7, 123, 23, 13, 124, 0]
MODES = [("energy", 0.7), ("obligate", 0.7)]

failures = []
for mode, thr in MODES:
    print(f"\n{mode} @ {thr}")
    for sid in CASES:
        py_stages, _ = web.cascade(sid, mode, thr)
        py_sets = [set(s) for s in py_stages]
        py_total = sum(len(s) for s in py_stages)

        rel = store.cascade(sid, mode, thr)
        rel_sets = [set(s["ids"]) for s in rel["stages"]]
        rel_total = rel["collapse"]

        ok = (py_sets == rel_sets and py_total == rel_total)
        print(f"  species {sid:3}  python={py_total:3}  relate={rel_total:3}  "
              f"{'OK' if ok else 'MISMATCH'}")
        if not ok:
            failures.append((mode, thr, sid, py_sets, rel_sets))

if failures:
    print("\nFAILED:")
    for f in failures:
        print(" ", f)
    sys.exit(1)

print("\nparity OK — Python engine and Relate Cypher agree on every stage")
