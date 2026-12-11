# Trophic — a resilience workbench for food webs

> **Remove one species. See what falls — and what to protect.**

Trophic turns a real food web into an embedded graph and answers three questions that a flat table can't:

1. **Forward:** if this species disappears, what starves — and in what order?
2. **Inverse:** which *one* species, if kept alive, saves the most? What is the smallest set to restore?
3. **Uncertain:** the links aren't certain. How much does the answer depend on which links are real?

It runs on **[Relate by Neo4j](https://relatedb.ai)** — an open-source, embedded Cypher graph database — as a single `48 KB` `.rl` file. No server, no signup, no export step.

**For judges:** [`JUDGES.md`](JUDGES.md) — 1-, 5-, and 15-minute paths, a rubric map, and honest limits. **Model card:** [`MODEL.md`](MODEL.md) — definitions, assumptions, the confidence prior, and what is (and isn't) validated.

![Trophic live UI](mockup/trophic-live.png)

---

## The point in one result

Take the **Florida Bay** food web, remove **Benthic Phytoplankton** (a basal producer):

| Model | Species lost | Reading |
|---|---|---|
| **Obligate-loss** (dies only with *zero* prey) | **0** | "The web is robust." |
| **Energy-budget, 50%** | **0** | "Still robust." |
| **Energy-budget, 60%** | **61** | "Wait." |
| **Energy-budget, 70%** | **83 of 125** | "The base of the web is the keystone." |

The web *looks* robust under the simple rule and collapses under the energy rule. That gap is the product: **losing 30% of your food matters, and a graph is how you see it.**

The top keystones are not the sharks — they are the base:

| Rank | Species | Role | Collapse if removed |
|---|---|---|---|
| 1 | Benthic Phytoplankton | producer | 83 |
| 2 | Benthic POC | detritus | 78 |
| 3 | Benthic Flagellates | primary consumer | 75 |
| 4 | Epiphytes | producer | 4 |

And the inverse result is just as sharp: **restore 5 species → only 4 of the 83 remain lost.**

Under link uncertainty (300 sampled plausible webs): **min 25 · median 83 · p95 88 · max 92**; about **17 species die in every web**, while **79 depend on which links are real**.

---

## How it uses Relate (and why)

- **Mode: single file** — `trophic/data/florida-bay.rl` (48 KB).
- **Why this mode:** a food web is an artifact. A judge can email the file, commit it, or open it with `relate` and see the whole graph. No server to deploy, nothing to seed. The app opens it **read-only**; simulations never mutate it.
- **What the graph models:**
  - `(:Species {id, name, group, role, level, basal, indeg, outdeg})`
  - `(:Species)-[:EATS {energy, confidence}]->(:Species)`
  - The forward cascade runs as **real Cypher against the store** — one query per extinction stage. The UI shows the exact query that just ran.
- **Where the data lives:** `trophic/data/florida-bay.rl`

Direct query:

```bash
relate -d trophic/data/florida-bay.rl --read-only --mode table \
  "MATCH (s:Species) WHERE s.name = 'Benthic Phytoplankton'
   RETURN s.id, s.role, s.level, s.basal"

relate -d trophic/data/florida-bay.rl --read-only --mode table \
  "MATCH (prey:Species)-[e:EATS]->(pred:Species)
   WHERE pred.name = 'Sharks'
   RETURN prey.name, e.energy, e.confidence LIMIT 10"
```

MCP (so an agent can ask the same store):

```bash
relate serve --mcp stdio --database trophic/data/florida-bay.rl --read-only
```

### Where Relate does the work

| What you get | Relate capability | Where |
|---|---|---|
| The persistent graph | Single-file `.rl`, 125 nodes, 1,938 relationships, index on `:Species(id)` | `trophic/data/florida-bay.rl` |
| The forward cascade | Read-only Cypher, one query per extinction stage | `trophic/relate_store.py` |
| Every result traceable | The exact Cypher is returned with the result and shown in the UI | `trophic/web/app.js` |
| Build the store | `relate import` from the CSVs in one pass | `Makefile` (`make store`) |
| Query it from an agent | `relate serve --mcp --read-only` | `README.md` |
| Inspect it by hand | `relate -d ... --read-only --mode table` | `JUDGES.md` |

---

## Run it

**Prerequisites:** Python 3.10+ and the `relate` CLI. No Python packages.

```bash
# 1. Install Relate (macOS / Linux; see relatedb.ai for Windows)
curl -sSfL https://relatedb.ai/install.sh | bash
export PATH="$HOME/.local/bin:$PATH"

# 2. Run the app (the committed store is already built)
PYTHONPATH=. python3 -m trophic.api --port 8788
```

Open **http://127.0.0.1:8788**.

### Rebuild the store from source data (optional)

```bash
# Re-derive the clean CSVs and layout from the raw SNAP files
python3 scripts/prepare_data.py

# Build the .rl store in one streaming pass
relate import --database trophic/data/florida-bay.rl \
  --nodes Species=trophic/data/import_species.csv \
  --relationships EATS=trophic/data/import_edges.csv
```

### Make targets

```bash
make data     # prepare CSVs + graph.json
make store    # rebuild trophic/data/florida-bay.rl
make run      # start the API on :8788
make test     # end-to-end API smoke test
make shot     # render a screenshot with headless Chrome
```

---

## What's on screen

- **Left — species.** All 125 taxa grouped by trophic role, each annotated with how many species would die if it were removed (the forward keystone score).
- **Center — the web.** A layered food-web graph: prey on the left, apex predators on the right. Click any node to run the cascade; extinct species grey out **stage by stage**, badges show the stage.
- **Right — three analyses:**
  - **Cascade:** total lost, stage-by-stage bars, top keystones, and the Cypher that produced it.
  - **Protect / Restore (inverse):** "keep one doomed species alive → saves N"; then a greedy minimum restoration set.
  - **Uncertainty:** Monte Carlo over link confidence — the collapse distribution and the species whose fate depends on uncertain links.

Use the **mode toggle** to compare *obligate-loss* and *energy-budget*, and the **tolerance slider** to see fragility move.

---

## Models (explicit, because the assumptions are the argument)

**Forward cascade.** Start with all species alive except the removed one; repeat until stable:

- *Obligate-loss:* a non-basal consumer dies when it has **zero** living prey.
- *Energy-budget:* a consumer dies when its remaining prey energy is **< `threshold × original`**. Energy is a link-count proxy (each edge = 1.0), because the SNAP web is binary.
- **Basal** species (producers and detritus) never starve; they are the base of the web.

**Inverse.**
- *Protect-one:* for each species that dies in the baseline, force it to survive and re-run; rank by lives saved.
- *Minimal restoration:* greedily pick the doomed species whose survival reduces the remaining collapse the most.

**Uncertainty.** Each edge is present independently with probability = its confidence, then the cascade is re-run. Confidence is a transparent provenance prior, not ground truth:
- both endpoint groups known, no detritus → **0.95**
- either group unknown → **0.82**
- otherwise → **0.90**

**Why the inverse and Monte Carlo run in Python.** They require hundreds of model evaluations; the forward cascade is executed in Cypher through Relate, and the store is the source of truth. The Python engine is validated against the Cypher result (the first stage and the full cascade agree).

---

## Data

**Florida Bay food web** — SNAP / Ulanowicz, Bondavalli & Egnotovich (1997), *Network analysis of trophic dynamics in South Florida ecosystems*, Annual Report to the USGS Biological Resources Division.
<https://snap.stanford.edu/data/Florida-bay.html>

Raw: 128 compartments, 2,106 directed carbon-flow edges. We drop three **infrastructure** nodes (`Input`, `Output`, `Respiration`) and model the remaining **125 species / 1,938 feeding links**. See `trophic/data/README.md` for the full classification and assumptions.

---

## Honest limitations

- This is a **structural fragility screen**, not a population forecast. Real decisions need population dynamics, spatial structure, and stochasticity.
- The web is **binary**; "energy" is a link-count proxy.
- Link **confidence is a prior**, not a measurement.
- The **tolerance threshold is a lens**, not a truth — which is exactly why it's a slider, and why the uncertainty panel reports a range.

What it is genuinely good for: **teaching**, **science communication**, and **first-pass triage** ("which nodes are structurally load-bearing?") — with the graph as the explanation, every time.

---

## Demo video script (90 seconds)

1. **0:00** — "This is a real food web: 125 species, 1,938 feeding links, in one 48 KB Relate file."
2. **0:10** — Click **Benthic Phytoplankton** → "83 species collapse over 6 stages. Watch the base fall first."
3. **0:25** — Point at the **Cypher** link → "That's not a black box — this is the query Relate just ran, one per stage."
4. **0:35** — Switch to **Obligate-loss** → "Same removal, zero deaths. The simple rule says the web is robust; the energy rule says it isn't. That gap is the point."
5. **0:50** — Back to 70%. **Protect / Restore:** "Keep one species alive and save 10; restore 5 and only 4 of 83 remain lost."
6. **1:05** — **Run 400 webs** → "Under link uncertainty: 25 to 92 lost, median 83. 17 die in every web; 79 depend on which links are real."
7. **1:20** — "One file, read-only, queryable over Cypher and MCP. Clone it, run it, ask it yourself."

---

## Repository layout

```
JUDGES.md                   # 1/5/15-minute paths + rubric map
MODEL.md                    # model card: definitions, assumptions, validation
README.md
LICENSE
Makefile
trophic/
  data/
    florida-bay.rl          # the persistent Relate store (48 KB)
    species.csv  edges.csv  # clean data
    import_*.csv            # neo4j-admin import inputs
    graph.json              # graph + layered layout for the UI
  engine.py                 # forward cascade, inverse, Monte Carlo
  relate_store.py           # Cypher cascade through the relate CLI
  api.py                    # stdlib HTTP API (no dependencies)
  web/                      # index.html, app.js, style.css
scripts/
  prepare_data.py           # SNAP raw -> clean CSVs + layout
  sweep.py                  # threshold sweep
  test_engine.py            # engine smoke test
  test_parity.py            # Python <-> Relate Cypher parity
  run_api_test.py           # end-to-end API test
  launch.py                 # detached server + open Chrome
  shot.py                   # headless screenshot
mockup/
  trophic-live.png          # screenshot used above
```

---

## Hackathon checklist

- [x] Public GitHub repo
- [ ] Add topics **`relate`** (required) and **`relate-neo4j-hackathon`** (recommended)
- [x] Persistent Relate store committed: `trophic/data/florida-bay.rl`
- [x] Working code, README, and setup instructions
- [x] README answers *how* and *why* Relate, and which mode
- [x] `JUDGES.md` (1/5/15-minute paths + rubric map) and `MODEL.md` (model card)
- [x] Automated checks: `make test` (Python↔Cypher parity + API)
- [ ] 1–2 min demo video (script above)

## License

Code: MIT. Data: cited above; please preserve the attribution.
