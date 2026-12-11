# For the judges — try Trophic in 1, 5, or 15 minutes

**Trophic** is a counterfactual resilience workbench for food webs. Remove a species, watch the cascade; find the smallest set to protect or restore; see how much the answer depends on uncertain links. It runs on **Relate by Neo4j** as a single **48 KB `.rl` file**.

The demo dataset is the **Florida Bay** food web: 125 species, 1,938 feeding links, no server.

---

## 1 minute — see the result

**No install:** open [`mockup/trophic-live.png`](mockup/trophic-live.png).

**With the repo:**

```bash
git clone <this-repo> && cd relatedbHaCKATHON
curl -sSfL https://relatedb.ai/install.sh | bash     # the relate CLI, signature-checked
export PATH="$HOME/.local/bin:$PATH"
make launch                                          # → http://127.0.0.1:8788
```

**What to look at:**

- **Benthic Phytoplankton** is selected on load. The title says *Removing Benthic Phytoplankton*; the right panel says **83 of 125 species lost across 6 stages**.
- The nodes grey out **stage by stage**; the base of the web falls first.
- The badge in the Cascade card says **via Relate · Cypher**.
- **The one-click contrast:** switch the mode to **Obligate-loss**. The same removal now kills **0**. That gap — the web looks robust until you account for energy — is the whole argument.

---

## 5 minutes — the store and the engine

```bash
# 1. The store is one file: 125 species, 1,938 EATS relationships, indexed on :Species(id)
relate info -d trophic/data/florida-bay.rl

# 2. The graph is a real Cypher database
relate -d trophic/data/florida-bay.rl --read-only --mode table \
  "MATCH (s:Species) WHERE s.name = 'Benthic Phytoplankton'
   RETURN s.id, s.role, s.level, s.basal"

# 3. The first extinction stage — the app runs this shape once per stage
relate -d trophic/data/florida-bay.rl --read-only --mode table \
  "MATCH (s:Species)
   WHERE s.basal = false AND s.id <> 7
   OPTIONAL MATCH (p:Species)-[e:EATS]->(s)
   WITH s, sum(e.energy) AS total,
        sum(CASE WHEN p.id IS NOT NULL AND p.id <> 7 THEN e.energy ELSE 0 END) AS remaining
   WHERE total > 0 AND remaining < 0.7 * total
   RETURN collect(s.name) AS first_stage, count(s) AS n"
```

Expected first stage: `Benthic Flagellates`, `Benthic Ciliates`, `Herbivorous Shrimp` (3 species).

```bash
# 4. The engine and the API, end to end
make test
```

`make test` runs the **Python ↔ Relate parity check** (six species × two models, every stage identical) and the **API test**, which prints the Relate cascade (`83`, stages `[3,6,5,28,39,2]`), the inverse, the keystone ranking, the uncertainty range, and the obligate contrast (`0`).

---

## 15 minutes — the whole thing

```bash
make run        # http://127.0.0.1:8788
```

- **Click any species** → the cascade runs through Relate, one Cypher query per stage.
- **View the Cypher that just ran** → the exact queries, under the result. Every number is traceable to the query that produced it.
- **Protect / Restore** → the inverse: which one doomed species, kept alive, saves the most; and the greedy minimum restoration set.
- **Uncertainty** → sample 400 plausible webs (each edge present with its confidence) and see the distribution plus the species whose fate depends on uncertain links.
- Read [`MODEL.md`](MODEL.md) for the definitions, assumptions, and what is — and is not — validated.

---

## Where to look, per judging criterion

| Criterion (weight) | Where |
|---|---|
| **Creativity** (10) | Counterfactual **and inverse** **and** uncertainty on an embedded graph; the base-of-the-web insight; a consumer-facing workbench in an enterprise-heavy gallery. |
| **Relate and connected context** (30) | Single-file store `trophic/data/florida-bay.rl`; the forward cascade is **real Cypher**, one query per stage (`trophic/relate_store.py`); read-only MCP; the Cypher drawer in the UI; the store is the source of truth, not a cache. |
| **Functionality and completeness** (25) | Forward cascade, protect-one, minimal restoration, Monte Carlo, JSON API, interactive UI; `make test` covers parity and the API. |
| **Usefulness** (20) | Teaching, science communication, and first-pass conservation triage; `MODEL.md` states the scope and the limits honestly. |
| **Documentation and reproducibility** (15) | This file; `README.md`; `MODEL.md`; `trophic/data/README.md`; `make data`, `make store`, `make test`, `make run`. |

## Where Relate does the work

| What you get | Relate capability | Where |
|---|---|---|
| The persistent graph | Single-file `.rl`, 125 nodes, 1,938 relationships, index on `:Species(id)` | `trophic/data/florida-bay.rl` |
| The forward cascade | Read-only Cypher, one query per extinction stage | `trophic/relate_store.py` |
| Every result traceable | The exact Cypher is returned with the result and shown in the UI | `trophic/web/app.js` |
| Build the store | `relate import` from the CSVs in one pass | `Makefile` (`make store`) |
| Query it from an agent | `relate serve --mcp stdio --database ... --read-only` | `README.md` |
| Inspect it by hand | `relate -d ... --read-only --mode table/…` | this file, `README.md` |

## Honest limits

- **Not a forecast.** Trophic is a structural fragility screen. Real conservation decisions need population dynamics, spatial structure, and stochasticity.
- **Binary web.** Energy is a link-count proxy (each edge = 1.0); link confidence is a provenance **prior**, not a measurement.
- **Threshold-dependent.** The 0 → 61 → 83 transition as tolerance rises is the point, not a bug. The slider and the uncertainty panel expose it.
- **One dataset.** Florida Bay. The importer is dataset-agnostic, but the engine has **not** been externally validated against published removal experiments yet — that plan is in `MODEL.md`.
- **No clinical or policy verdicts.** Every result is an explanation of a graph, not advice.

## Read next

- [`MODEL.md`](MODEL.md) — definitions, assumptions, confidence prior, validation plan.
- [`README.md`](README.md) — the pitch, the result, and how to run it.
- [`trophic/data/README.md`](trophic/data/README.md) — data provenance and the classification rules.
