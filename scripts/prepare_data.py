#!/usr/bin/env python3
"""Prepare the Florida Bay food web for Trophic.

Reads the raw SNAP files (Florida-bay.txt + Florida-bay-meta.csv) and writes:

  trophic/data/species.csv   one row per organism/compartment that can starve
  trophic/data/edges.csv     prey,predator,energy,confidence
  trophic/data/graph.json    the same graph + a layered layout for the UI

Model notes (kept deliberately explicit so the assumptions are auditable):
  * Input / Output / Respiration are infrastructure, not species: dropped.
  * Detritus compartments (Water POC, Benthic POC, DOC) are basal resources.
  * A taxon with no prey among species (only the external Input) is a producer.
  * The SNAP web is binary, so energy is a link-count proxy (1.0 per edge).
  * Link confidence is a transparent provenance prior:
        both groups known, no detritus  -> 0.95
        either group unknown            -> 0.82
        otherwise                       -> 0.90
"""

import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / ".setup" / "foodweb"
OUT = ROOT / "trophic" / "data"

SPECIAL_NAMES = {"Input", "Output", "Respiration"}
DETRITUS_NAMES = {"Water POC", "Benthic POC", "DOC"}


def is_detritus(meta, s):
    return meta[s]["group"] == "Detritus" or meta[s]["name"] in DETRITUS_NAMES


def load_meta():
    meta = {}
    with open(RAW / "Florida-bay-meta.csv", newline="") as f:
        for row in csv.DictReader(f):
            meta[int(row["node_id"])] = {
                "name": row["name"].strip(),
                "group": row["group"].strip(),
            }
    return meta


def load_edges(meta):
    specials = {i for i, m in meta.items() if m["name"] in SPECIAL_NAMES}
    edges = []
    with open(RAW / "Florida-bay.txt") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            a, b = line.split()[:2]
            a, b = int(a), int(b)
            if a in specials or b in specials:
                continue
            edges.append((a, b))
    return specials, edges


def classify(meta, edges):
    species = sorted(i for i in meta if meta[i]["name"] not in SPECIAL_NAMES)
    sset = set(species)

    inc = defaultdict(set)
    out = defaultdict(set)
    for a, b in edges:
        if a in sset and b in sset:
            inc[b].add(a)
            out[a].add(b)

    # basal resources: detritus + taxa with no prey among species
    basal = set()
    for s in species:
        if is_detritus(meta, s) or not inc[s]:
            basal.add(s)

    # trophic level by iterative prey averaging (base = 1.0)
    tl = {s: 1.0 for s in species}
    for _ in range(60):
        nxt = {}
        for s in species:
            if s in basal or not (inc[s] & sset):
                nxt[s] = 1.0
                continue
            prey = [p for p in inc[s]]
            nxt[s] = 1.0 + sum(tl[p] for p in prey) / len(prey)
        tl = {s: 0.6 * tl[s] + 0.4 * nxt[s] for s in species}

    # probe a few stable traits
    for s in species:
        tl[s] = round(tl[s], 3)

    return species, inc, out, basal, tl


def role_of(meta, s, basal, tl):
    if s in basal:
        return "detritus" if is_detritus(meta, s) else "producer"
    level = tl[s]
    if level < 2.4:
        return "primary"
    if level < 3.1:
        return "secondary"
    if level < 3.9:
        return "predator"
    return "apex"


def confidence(meta, a, b):
    ga, gb = meta[a]["group"], meta[b]["group"]
    if ga and gb and "Detritus" not in (ga, gb):
        return 0.95
    if not ga or not gb:
        return 0.82
    return 0.90


def layout(species, meta, inc, out, tl, basal):
    """Layered, left-to-right layout: trophic level -> column."""
    bins = [(0.0, 1.5), (1.5, 2.2), (2.2, 2.8), (2.8, 3.4), (3.4, 4.2), (4.2, 99.0)]
    cols = [[] for _ in bins]
    for s in species:
        placed = False
        for k, (lo, hi) in enumerate(bins):
            if lo <= tl[s] < hi or k == len(bins) - 1:
                cols[k].append(s)
                placed = True
                break
        if not placed:
            cols[-1].append(s)

    width, height = 1000, 820
    xs = [95, 255, 415, 575, 735, 905]
    rng = random.Random(11)
    pos = {}
    for k, col in enumerate(cols):
        col.sort(key=lambda s: (tl[s], -(len(inc[s]) + len(out[s])), meta[s]["name"]))
        n = len(col)
        top, bot = 64, height - 52
        step = (bot - top) / max(1, n)
        for i, s in enumerate(col):
            x = xs[k] + rng.uniform(-13, 13)
            y = top + step * (i + 0.5) + rng.uniform(-4, 4)
            pos[s] = (round(x, 1), round(y, 1))
    return pos, width, height


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = load_meta()
    specials, raw_edges = load_edges(meta)
    species, inc, out, basal, tl = classify(meta, raw_edges)

    total_deg = {s: len(inc[s]) + len(out[s]) for s in species}
    labeled = set(sorted(species, key=lambda s: -total_deg[s])[:20])

    pos, width, height = layout(species, meta, inc, out, tl, basal)

    roles = Counter(role_of(meta, s, basal, tl) for s in species)

    # species.csv
    with open(OUT / "species.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "group", "role", "level", "basal", "indeg", "outdeg"])
        for s in species:
            w.writerow([s, meta[s]["name"], meta[s]["group"],
                        role_of(meta, s, basal, tl), tl[s], int(s in basal),
                        len(inc[s]), len(out[s])])

    # edges.csv
    with open(OUT / "edges.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["prey", "predator", "energy", "confidence"])
        for a, b in raw_edges:
            if a in set(species) and b in set(species):
                w.writerow([a, b, 1.0, confidence(meta, a, b)])

    # import-ready CSVs for `relate import` (neo4j-admin header syntax)
    with open(OUT / "import_species.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id:ID(Species)", "name", "group", "role", "level:float",
                    "basal:boolean", "indeg:int", "outdeg:int"])
        for s in species:
            w.writerow([s, meta[s]["name"], meta[s]["group"],
                        role_of(meta, s, basal, tl), tl[s],
                        "true" if s in basal else "false",
                        len(inc[s]), len(out[s])])

    with open(OUT / "import_edges.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([":START_ID(Species)", ":END_ID(Species)", "energy:float", "confidence:float"])
        for a, b in raw_edges:
            if a in set(species) and b in set(species):
                w.writerow([a, b, 1.0, confidence(meta, a, b)])

    # graph.json (what the UI consumes)
    nodes = []
    for s in species:
        x, y = pos[s]
        nodes.append({
            "id": s,
            "name": meta[s]["name"],
            "group": meta[s]["group"],
            "role": role_of(meta, s, basal, tl),
            "level": tl[s],
            "basal": s in basal,
            "indeg": len(inc[s]),
            "outdeg": len(out[s]),
            "x": x, "y": y,
            "r": round(3.8 + min(5.5, math.sqrt(total_deg[s]) * 0.7), 2),
            "label": s in labeled,
        })

    edges = []
    for a, b in raw_edges:
        if a in set(species) and b in set(species):
            edges.append([a, b, 1.0, confidence(meta, a, b)])

    graph = {
        "dataset": {
            "name": "Florida Bay",
            "source": "SNAP / Ulanowicz, Bondavalli & Egnotovich (1997)",
            "citation": "Network analysis of trophic dynamics in South Florida ecosystems, "
                        "Annual Report to the USGS Biological Resources Division.",
            "nodes": len(species),
            "edges": len(edges),
            "raw_edges": len(raw_edges),
            "dropped_infrastructure": sorted(
                [meta[i]["name"] for i in specials if i in meta]),
            "assumptions": [
                "Binary web: energy is a link-count proxy (1.0 per edge).",
                "Producer/detritus compartments are basal and never starve.",
                "Link confidence is a provenance prior (0.82-0.95), not ground truth.",
            ],
        },
        "width": width,
        "height": height,
        "species": nodes,
        "edges": edges,
    }
    with open(OUT / "graph.json", "w") as f:
        json.dump(graph, f, indent=1)

    print(f"species={len(species)} edges={len(edges)} (raw {len(raw_edges)})")
    print("roles:", dict(roles))
    print("basal:", len(basal), "labeled:", len(labeled))
    print("levels:", round(min(tl.values()), 2), "..", round(max(tl.values()), 2))


if __name__ == "__main__":
    main()
