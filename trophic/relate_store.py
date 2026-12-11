"""Thin client around the `relate` CLI.

The forward cascade is executed as real Cypher against the persistent
florida-bay.rl store — one query per extinction stage. Inverse and Monte Carlo
analyses run in-process (see engine.py) because they need hundreds of model
evaluations; the store is opened read-only and never mutated.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

HOME_BIN = Path.home() / ".local" / "bin" / "relate"


def find_binary() -> str:
    env = os.environ.get("RELATE_BIN")
    if env:
        return env
    found = shutil.which("relate")
    if found:
        return found
    if HOME_BIN.exists():
        return str(HOME_BIN)
    raise FileNotFoundError(
        "relate CLI not found. Install: curl -sSfL https://relatedb.ai/install.sh | bash"
    )


class RelateStore:
    def __init__(self, path):
        self.path = str(path)
        self.bin = find_binary()

    # ── low level ────────────────────────────────────────────
    def query(self, cypher: str, timeout: int = 60):
        proc = subprocess.run(
            [self.bin, "-d", self.path, "--read-only", "--mode", "envelope", cypher],
            capture_output=True, text=True, timeout=timeout,
        )
        if proc.returncode != 0:
            raise RuntimeError((proc.stderr or proc.stdout).strip())
        payload = json.loads(proc.stdout)
        return payload.get("rows", [])

    def info(self):
        nodes = self.query("MATCH (n:Species) RETURN count(n) AS n")[0]["n"]
        edges = self.query("MATCH ()-[r:EATS]->() RETURN count(r) AS n")[0]["n"]
        return {"ready": True, "path": self.path, "nodes": nodes, "edges": edges}

    # ── forward cascade, in Cypher ───────────────────────────
    def cascade(self, removed, mode="energy", thr=0.7):
        base = self.query("MATCH (s:Species) RETURN s.id AS id, s.basal AS basal")
        all_ids = [r["id"] for r in base]
        alive = set(all_ids)
        alive.discard(removed)

        stages, queries = [], []
        predicate = "rem = 0" if mode == "obligate" else f"(total = 0 OR rem < {thr} * total)"

        for _ in range(len(all_ids) + 1):
            if not alive:
                break
            alive_list = sorted(alive)
            q = (
                "MATCH (s:Species)\n"
                f"WHERE s.basal = false AND s.id IN {alive_list}\n"
                "OPTIONAL MATCH (p:Species)-[e:EATS]->(s)\n"
                "WITH s, sum(e.energy) AS total,\n"
                f"     sum(CASE WHEN p.id IS NOT NULL AND p.id IN {alive_list} "
                "THEN e.energy ELSE 0 END) AS rem\n"
                f"WHERE {predicate}\n"
                "RETURN collect(s.id) AS ids, collect(s.name) AS names"
            )
            rows = self.query(q)
            ids = sorted(rows[0]["ids"]) if rows else []
            names = rows[0]["names"] if rows else []
            if not ids:
                break
            # keep names aligned to the sorted ids
            name_map = dict(zip(rows[0]["ids"], rows[0]["names"]))
            stages.append({
                "stage": len(stages) + 1,
                "ids": ids,
                "names": [name_map[i] for i in ids],
                "count": len(ids),
            })
            queries.append(q)
            alive -= set(ids)

        extinct = sorted(set(all_ids) - alive - {removed})
        return {"stages": stages, "extinct": extinct, "queries": queries,
                "collapse": sum(s["count"] for s in stages)}

    def keystone_via_cypher(self, removed, mode="energy", thr=0.7):
        """One deterministic cascade through Relate (used to prove parity)."""
        return self.cascade(removed, mode, thr)
