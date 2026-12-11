#!/usr/bin/env python3
"""Trophic engine: forward cascade, keystone ranking, inverse, uncertainty.

Everything here runs in-process over the graph loaded from Relate (or from
graph.json as a fallback). The store stays read-only; simulations never mutate
it.

Core model
----------
A *consumer* starves when it has no food left among living prey.
  obligate   : dies when remaining prey energy == 0
  energy     : dies when remaining < threshold * original prey energy
Producers and detritus are basal resources and never starve (unless removed).

Uncertainty
-----------
Each edge is present independently with probability = its confidence. Monte
Carlo samples plausible webs and reports the collapse distribution plus a
per-species extinction probability.
"""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "graph.json"


def _percentile(sorted_vals, q):
    if not sorted_vals:
        return 0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


class FoodWeb:
    def __init__(self, path=DATA):
        with open(path) as f:
            self.raw = json.load(f)

        self.species = self.raw["species"]
        self.n = len(self.species)
        self.ids = [s["id"] for s in self.species]
        self.idx = {sid: i for i, sid in enumerate(self.ids)}
        self.name = {s["id"]: s["name"] for s in self.species}

        self.base = {i for i, s in enumerate(self.species) if s["basal"]}
        self.consumers = [i for i in range(self.n) if i not in self.base]

        self.edges = self.raw["edges"]  # [prey_id, predator_id, energy, confidence]
        self.conf = [e[3] for e in self.edges]

        self.prey = [[] for _ in range(self.n)]  # consumer -> [(prey_idx, energy, edge_idx)]
        self.pred = [[] for _ in range(self.n)]
        for ei, (a, b, w, _c) in enumerate(self.edges):
            ai, bi = self.idx[a], self.idx[b]
            self.prey[bi].append((ai, w, ei))
            self.pred[ai].append((bi, w, ei))

    # ── forward ──────────────────────────────────────────────
    def cascade(self, removed, mode="obligate", thr=0.5,
                edge_ok=None, protected=frozenset()):
        """Return (stages, alive) for removing `removed` (a species id)."""
        removed_i = self.idx[removed] if isinstance(removed, str) else removed
        alive = [True] * self.n
        alive[removed_i] = False
        protected = set(protected)

        stages = []
        while True:
            dying = []
            for s in self.consumers:
                if not alive[s] or s in protected:
                    continue
                total = 0.0
                remaining = 0.0
                for (p, w, ei) in self.prey[s]:
                    if edge_ok is not None and not edge_ok[ei]:
                        continue
                    total += w
                    if alive[p]:
                        remaining += w
                if mode == "obligate":
                    starves = (remaining == 0)
                else:
                    starves = (total == 0) or (remaining < thr * total)
                if starves:
                    dying.append(s)
            if not dying:
                break
            for s in dying:
                alive[s] = False
            stages.append(dying)

        return [[self.ids[i] for i in stage] for stage in stages], \
               {self.ids[i] for i in range(self.n) if alive[i]}

    def _count_dead(self, removed_i, mode, thr, edge_ok=None, protected=frozenset()):
        stages, alive = self.cascade(removed_i, mode, thr, edge_ok, protected)
        return sum(len(s) for s in stages), stages

    def keystone_ranking(self, mode="obligate", thr=0.5, top=None):
        """For every species, how much collapses if it is removed."""
        rows = []
        for s in self.species:
            count, stages = self._count_dead(s["id"], mode, thr)
            rows.append({
                "id": s["id"], "name": s["name"], "role": s["role"],
                "collapse": count, "stages": len(stages),
            })
        rows.sort(key=lambda r: (-r["collapse"], r["name"].lower()))
        return rows[:top] if top else rows

    # ── inverse ──────────────────────────────────────────────
    def protect_one(self, removed, mode="obligate", thr=0.5, top=8):
        """If one doomed species could be guaranteed to survive, which saves most?"""
        baseline, stages = self._count_dead(removed, mode, thr)
        if baseline == 0:
            return {"baseline": 0, "protectors": []}

        # species that die in the baseline
        dead_ids = {sid for stage in stages for sid in stage}
        candidates = [self.idx[sid] for sid in dead_ids]

        rows = []
        for c in candidates:
            count, _ = self._count_dead(removed, mode, thr, protected={c})
            saved = baseline - count
            if saved > 0:
                rows.append({
                    "id": self.ids[c], "name": self.name[self.ids[c]],
                    "role": self.species[c]["role"],
                    "saved": saved, "remaining": count,
                })
        rows.sort(key=lambda r: (-r["saved"], r["name"].lower()))
        return {"baseline": baseline, "protectors": rows[:top]}

    def minimal_restoration(self, removed, mode="obligate", thr=0.5, max_set=5):
        """Greedily pick the fewest doomed species to keep alive to stop the cascade."""
        baseline, stages = self._count_dead(removed, mode, thr)
        if baseline == 0:
            return {"baseline": 0, "set": []}

        dead_ids = {sid for stage in stages for sid in stage}
        candidates = [self.idx[sid] for sid in dead_ids if sid != removed]

        protected = set()
        current = baseline
        chosen = []
        for _ in range(max_set):
            best_c, best_count = None, current
            for c in candidates:
                if c in protected:
                    continue
                count, _ = self._count_dead(removed, mode, thr, protected=protected | {c})
                if count < best_count:
                    best_c, best_count = c, count
            if best_c is None:
                break
            protected.add(best_c)
            chosen.append({
                "id": self.ids[best_c], "name": self.name[self.ids[best_c]],
                "role": self.species[best_c]["role"],
                "remaining": best_count, "saved": baseline - best_count,
            })
            current = best_count
            if current == 0:
                break

        return {"baseline": baseline, "set": chosen, "remaining": current}

    # ── uncertainty ──────────────────────────────────────────
    def monte_carlo(self, removed, samples=400, mode="obligate", thr=0.5, seed=7):
        rng = random.Random(seed)
        removed_i = self.idx[removed]
        n_edges = len(self.edges)
        probs = [0] * self.n
        counts = []

        for _ in range(samples):
            edge_ok = [rng.random() < c for c in self.conf]
            stages, alive = self.cascade(removed_i, mode, thr, edge_ok)
            dead = [i for i in range(self.n) if self.ids[i] not in alive and i != removed_i]
            counts.append(len(dead))
            for d in dead:
                probs[d] += 1

        counts.sort()
        dist = {
            "min": counts[0] if counts else 0,
            "p05": round(_percentile(counts, 0.05), 1),
            "p50": round(_percentile(counts, 0.50), 1),
            "p95": round(_percentile(counts, 0.95), 1),
            "max": counts[-1] if counts else 0,
            "mean": round(sum(counts) / len(counts), 2) if counts else 0,
        }

        hist = Counter(counts)
        histogram = [{"count": k, "webs": hist[k]} for k in sorted(hist)]

        fragility = []
        for i in range(self.n):
            if i == removed_i:
                continue
            p = probs[i] / samples
            if p > 0:
                fragility.append({
                    "id": self.ids[i], "name": self.name[self.ids[i]],
                    "role": self.species[i]["role"], "prob": round(p, 3),
                })
        fragility.sort(key=lambda r: (-r["prob"], r["name"].lower()))

        return {"samples": samples, "dist": dist,
                "histogram": histogram, "fragility": fragility}

    # ── metadata ─────────────────────────────────────────────
    def describe(self):
        roles = Counter(s["role"] for s in self.species)
        return {
            "dataset": self.raw["dataset"],
            "width": self.raw["width"],
            "height": self.raw["height"],
            "roles": dict(roles),
        }


if __name__ == "__main__":
    web = FoodWeb()
    print("dataset:", web.describe()["dataset"])
    print("species:", web.n, "edges:", len(web.edges))

    top = web.keystone_ranking(top=10)
    print("\nTop keystones (obligate):")
    for r in top:
        print(f"  {r['collapse']:3}  {r['name']}  ({r['role']})")

    if top:
        target = top[0]["id"]
        stages, alive = web.cascade(target)
        print(f"\nRemoving {web.name[target]}: {sum(len(s) for s in stages)} lost "
              f"in {len(stages)} stages")
        inv = web.protect_one(target)
        print("  top protectors:", [(p["name"], p["saved"]) for p in inv["protectors"][:5]])
        res = web.minimal_restoration(target)
        print("  restore set:", [(p["name"], p["saved"]) for p in res["set"]])
        mc = web.monte_carlo(target, samples=120)
        print("  uncertainty:", mc["dist"])
