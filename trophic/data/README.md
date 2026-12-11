# Florida Bay food web — data notes

## Source

**Florida Bay food web** — SNAP (Stanford Network Analysis Project), from:

> Robert E. Ulanowicz, Cristina Bondavalli, and Michael S. Egnotovich (1997).
> *Network analysis of trophic dynamics in South Florida ecosystems — The Florida
> Bay Ecosystem.* Annual Report to the U.S. Geological Survey, Biological
> Resources Division.

Dataset page: <https://snap.stanford.edu/data/Florida-bay.html>

## Raw files

| File | Contents |
|---|---|
| `Florida-bay.txt` | directed edges `from to` (carbon flow from prey to consumer) |
| `Florida-bay-meta.csv` | `node_id, name, group` |

Raw statistics: **128 nodes, 2,106 edges**.

Re-download:

```bash
mkdir -p .setup/foodweb
curl -sSfL https://snap.stanford.edu/data/Florida-bay.txt.gz -o .setup/foodweb/Florida-bay.txt.gz
curl -sSfL https://snap.stanford.edu/data/Florida-bay-meta.csv.gz -o .setup/foodweb/Florida-bay-meta.csv.gz
gzip -dk .setup/foodweb/Florida-bay.txt.gz .setup/foodweb/Florida-bay-meta.csv.gz
```

## Processing

Run `python3 scripts/prepare_data.py`.

1. **Drop infrastructure nodes** — `Input` (125), `Output` (126), `Respiration` (127).
   They are bookkeeping, not organisms.
2. **Detritus** — `Water POC`, `Benthic POC`, `DOC` are basal resources.
3. **Basal species** — detritus plus any taxon with no prey among species (its only
   incoming edge was the external `Input`). Basal species do not starve.
4. **Trophic level** — iterative prey averaging, `TL = 1 + mean(TL(prey))`, base = 1.0.
5. **Role** — from trophic level: producer/detritus, primary (<2.4), secondary (<3.1),
   predator (<3.9), apex (≥3.9).
6. **Confidence prior** — the SNAP web has no link confidences, so we attach a
   transparent provenance prior:
   - both endpoint groups known, no detritus → 0.95
   - either group unknown → 0.82
   - otherwise → 0.90
7. **Energy** — the SNAP web is binary, so each edge carries `energy = 1.0`
   (a link-count proxy).

Resulting store: **125 species, 1,938 feeding links**.

## Output files

| File | Use |
|---|---|
| `species.csv` | clean species table |
| `edges.csv` | clean edge list `prey, predator, energy, confidence` |
| `import_species.csv` | neo4j-admin header format for `relate import` |
| `import_edges.csv` | relationship file for `relate import` |
| `graph.json` | graph + layered layout consumed by the UI |
| `florida-bay.rl` | the persistent Relate store (commit this) |

## Column dictionary (`species.csv`)

| Column | Meaning |
|---|---|
| `id` | SNAP node id |
| `name` | compartment name |
| `group` | SNAP group label (may be empty) |
| `role` | producer / detritus / primary / secondary / predator / apex |
| `level` | trophic level |
| `basal` | 1 if the taxon never starves (producer or detritus) |
| `indeg` | number of prey |
| `outdeg` | number of predators |

## Caveats

- The web is **binary**; energy is a link-count proxy, not measured carbon flux.
- Confidence values are a **prior**, not measurements.
- Classification thresholds are heuristic and documented so they can be challenged.
