# Trophic model card

| | |
|---|---|
| **Version** | 1.0 |
| **Date** | 2026-12-11 |
| **Status** | Research / demonstration. A structural fragility screen — **not a forecast**, not externally validated. |
| **Code** | `trophic/engine.py` (Python), `trophic/relate_store.py` (Cypher) |
| **Store** | `trophic/data/florida-bay.rl` |
| **Dataset** | Florida Bay food web (SNAP / Ulanowicz et al. 1997) |
| **License** | MIT (code); data cited in §12 |

---

## 1. What this model is

Trophic models **removal cascades on a directed food web**. It answers three questions:

1. **Forward:** remove species `x`; which consumers starve, and in what stages?
2. **Inverse:** which single doomed species, kept alive, saves the most? What is the smallest set to restore?
3. **Uncertain:** if each feeding link is only as reliable as its confidence, how much does the answer change?

Two forward models are provided, deliberately:

- **Obligate-loss** — a consumer dies only when it has **no** prey left.
- **Energy-budget** — a consumer dies when its remaining prey energy falls below a tolerance `θ` of its original prey energy.

The two models disagree sharply on the demo web (0 vs 83 lost for the same removal). That disagreement is the product: **the answer depends on how much food loss you think matters.**

---

## 2. Intended use

- **Teaching:** trophic cascades, keystone species, indirect effects, why "remove one species" is not a local question.
- **Science communication:** an interactive, explainable what-if for a real food web.
- **First-pass structural triage:** which nodes are structurally load-bearing in a dependency graph.
- **Method demonstration:** an embedded graph (Relate) with forward, inverse, and uncertainty analyses, where every result is a readable Cypher query.

## 3. Out of scope

Do **not** use this model as:

- a population viability analysis;
- a conservation or policy verdict without domain-expert review and field data;
- a spatial, seasonal, or stochastic population forecast;
- evidence about a specific ecosystem beyond the loaded graph;
- a source of precise collapse probabilities (the confidence values are a prior, not measurements).

---

## 4. Inputs and outputs

**Inputs**

| Input | Type | Default |
|---|---|---|
| Food web | `(:Species)-[:EATS {energy, confidence}]->(:Species)` | Florida Bay, 125 species / 1,938 links |
| Removed species | species id | — |
| Mode | `obligate` \| `energy` | `energy` |
| Tolerance `θ` | float in [0, 1] | `0.7` |
| Monte Carlo samples | int | `300` |

**Outputs**

- **Stages:** an ordered list of extinction sets `[D₁, D₂, …]`.
- **Extinct set:** all species that die, excluding the removed one.
- **Keystone score** `K(x)`: `|Extinct(x)|` for every species.
- **Protect-one:** for each doomed species, how many lives are saved if it survives.
- **Minimal restoration:** a greedy ordered set whose survival reduces the remaining collapse the most.
- **Uncertainty:** the distribution of `|Extinct|` over sampled webs, plus each species' extinction probability.

---

## 5. Formal definitions

Let

- `S` be the set of species (125);
- `B ⊆ S` be **basal** species — producers and detritus (17) — which never starve unless removed;
- `C = S \ B` be consumers (108);
- `E ⊆ S × S × ℝ≥0 × [0,1]` be edges `(prey, consumer, energy, confidence)`.

For a consumer `c ∈ C`, define its total prey energy and its remaining (living) prey energy at stage `t`:

```
inflow(c)  = Σ { e : (p, c, e, ·) ∈ E }
R_t(c)     = Σ { e : (p, c, e, ·) ∈ E, p ∈ A_t }
```

where `A_t` is the set of living species at stage `t`, and `A_0 = S \ {x}` for a removed species `x`.

**Death rule at stage `t`:**

```
Obligate:  c dies  ⇔  R_t(c) = 0
Energy:    c dies  ⇔  inflow(c) = 0  or  R_t(c) < θ · inflow(c)
```

```
D_t     = { c ∈ C ∩ A_t : c dies }
A_{t+1} = A_t \ D_t
```

Repeat until `D_t = ∅`. The **stages** are `D_1, D_2, …`; the **extinct set** is

```
Extinct(x) = S \ (A_∞ ∪ {x})
```

**Keystone score:** `K(x) = |Extinct(x)|`.

**Protect-one:** for `y ∈ Extinct(x)`, let `K(x; y)` be the collapse when `y` is protected (can never die). The saved lives are `K(x) − K(x; y)`.

**Minimal restoration:** greedily choose `R ⊆ Extinct(x)`, one species at a time, maximizing the reduction in `K(x; R)`; stop at `max_set = 5` or when no addition helps.

**Monte Carlo:** each edge `e` is present independently with probability `confidence(e)`; run the forward model `N` times; report the distribution of `|Extinct|` and the per-species extinction frequency.

---

## 6. Model assumptions

1. **Binary web.** The SNAP Florida Bay web has no flow magnitudes, so every edge carries `energy = 1.0`. "Energy" is therefore a **link-count proxy**, not measured carbon flux.
2. **Basal species never starve.** Producers and detritus are the base of the web; they are removed from the starvation rule but can still be the removed species.
3. **Removal is instantaneous and permanent.**
4. **No rewiring or adaptation.** Species do not switch prey, forage elsewhere, or evolve.
5. **No population dynamics.** There are no abundances, birth/death rates, or biomass dynamics.
6. **No spatial or seasonal structure.**
7. **Uncertainty is link presence only.** The Monte Carlo samples edges independently; it does not model correlated errors, species misidentification, or missing nodes.
8. **Confidence is a prior, not a measurement.** See §7.
9. **Trophic roles are heuristic.** See §7.
10. **Infrastructure is excluded.** The raw `Input`, `Output`, and `Respiration` compartments are not species and are dropped; detritus (`Water POC`, `Benthic POC`, `DOC`) is basal.

---

## 7. Graph construction and parameters

**Basal species.** A species is basal if it is detritus or if it has no prey among species (its only incoming edge was the external `Input`). Basal species do not starve.

**Trophic level.** Iterative prey averaging:

```
TL(s) = 1                                   if s ∈ B
TL(s) = 1 + mean(TL(p) for p ∈ prey(s))     otherwise
```

**Role (display only).**

| Role | Rule |
|---|---|
| producer / detritus | basal |
| primary | `TL < 2.4` |
| secondary | `2.4 ≤ TL < 3.1` |
| predator | `3.1 ≤ TL < 3.9` |
| apex | `TL ≥ 3.9` |

**Link confidence prior.** The SNAP web has no link confidences, so Trophic attaches a transparent provenance prior:

| Condition | Confidence |
|---|---|
| both endpoint groups known, no detritus | **0.95** |
| either endpoint group unknown | **0.82** |
| otherwise | **0.90** |

These are assumptions, not estimates. They are uniform within each class, so the uncertainty output should be read as **“what if links of this provenance are wrong at this rate,”** not as a calibrated probability.

**Energy.** `1.0` per edge (assumption 1).

---

## 8. Validation

### 8.1 Engine parity (automated)

The Python engine and the Relate Cypher cascade must agree on every stage. This is executable:

```bash
python3 scripts/test_parity.py
```

It runs **six species × two models** — including the three largest cascades (83, 78, 75), a small one (4/2), a tiny one (1), and a zero — and asserts that each stage contains exactly the same species in both implementations. Current result: **all stages identical.**

The parity check is part of `make test`.

### 8.2 Sensitivity to the tolerance (not validation)

Removing **Benthic Phytoplankton** (a basal producer) from the Florida Bay web:

| Mode | θ | Species lost | Stages |
|---|---|---|---|
| Obligate-loss | — | **0** | 0 |
| Energy-budget | 0.50 | **0** | 0 |
| Energy-budget | 0.60 | **61** | 11 |
| Energy-budget | 0.70 | **83** | 6 |

This is a **sensitivity analysis**, not a validation: it shows the result is threshold-dependent, which is why the threshold is a slider and the uncertainty panel reports a range. It also demonstrates the core ecological point — a web that looks robust under a binary rule can be fragile under a food-loss rule.

At θ = 0.7 the top keystones are:

| Rank | Species | Role | Collapse |
|---|---|---|---|
| 1 | Benthic Phytoplankton | producer | 83 |
| 2 | Benthic POC | detritus | 78 |
| 3 | Benthic Flagellates | primary consumer | 75 |
| 4 | Epiphytes | producer | 4 |

The inverse result for the top removal: **restore 5 species → only 4 of the 83 remain lost**; keeping one species alive (Benthic Crustaceans or Detritivorous Amphipods) saves 10.

### 8.3 Internal consistency

- **Protect-one arithmetic:** `saved = K(x) − K(x; y)` holds by construction and is checked in the API test.
- **Restoration monotonicity:** each chosen species weakly reduces the remaining collapse; the greedy set never increases it.
- **Uncertainty containment:** the deterministic result lies within the sampled range (25–92 at 300 samples; deterministic 83).

### 8.4 External validation — **not done**

Trophic has **not** been validated against published removal experiments or against independent food-web models. That is the honest gap. Planned benchmarks:

- **Paine (1969)** — removal of the starfish *Pisaster ochraceus* and the resulting community simplification.
- **Estes & Palmisano (1974)** — sea otter / urchin / kelp cascade.
- **Dunne, Williams & Martinez (2002)** — secondary-extinction curves and the robustness–connectance relationship.
- **Memmott, Waser & Price (2004)** — tolerance of pollination networks to species extinctions.
- **Allesina & Pascual (2009)** — eigenvector-based species importance for coextinctions.

A credible validation would load those webs, run the same cascade, and compare the ordering of keystones and the shape of the extinction curves to the published results. Until then, treat Trophic as a **teaching and triage tool**, not a validated ecological model.

---

## 9. Failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| Missing species or links | The web looks more robust than it is | Use a well-resolved web; report data gaps |
| Binary energy | Energy mode is ordinal, not quantitative | Do not read "energy" as biomass; use a weighted web for that |
| Confidence prior | Uncertainty may be over- or under-stated | Report the prior; treat probabilities as scenarios |
| Tolerance choice | Results swing from 0 to 83 | Expose the slider; report the range |
| Detritus as a fallback | Obligate mode can look robust because detritus is always food | Show both models; the contrast is the lesson |
| Cycles and omnivory | The fixed point converges, but ecological interpretation is complex | Treat stage order as a heuristic, not a timeline |
| Single dataset | Generalization unknown | The importer is dataset-agnostic; validate on more webs |

---

## 10. Ethical and decision considerations

- **Do not present a collapse number as a prediction.** It is a structural consequence of a graph and a rule.
- **Always show the assumptions.** The threshold, the binary energy, and the confidence prior change the answer.
- **Involve domain experts** before any conservation use.
- **No false precision.** Prefer ranges and stages over a single headline number.
- **Keep it local and auditable.** The store is a file; every result is a Cypher query a person can read.

---

## 11. Reproducibility

```bash
# Data: download the SNAP files (see trophic/data/README.md), then
python3 scripts/prepare_data.py          # clean CSVs + graph.json
make store                               # rebuild trophic/data/florida-bay.rl
make test                                # parity + API, end to end
make run                                 # http://127.0.0.1:8788
```

Environment: Python 3.10+ and the `relate` CLI (1.5+; built and tested with 1.6.0). **No Python third-party packages.**

---

## 12. Data provenance

**Florida Bay food web** — SNAP (Stanford Network Analysis Project), from:

> R. E. Ulanowicz, C. Bondavalli, and M. S. Egnotovich (1997).
> *Network analysis of trophic dynamics in South Florida ecosystems — The Florida Bay Ecosystem.*
> Annual Report to the U.S. Geological Survey, Biological Resources Division.
> <https://snap.stanford.edu/data/Florida-bay.html>

Raw: 128 compartments, 2,106 directed carbon-flow edges. After dropping `Input`, `Output`, and `Respiration`: **125 species, 1,938 links**. Classification and confidence rules: §7 and `trophic/data/README.md`.

---

## 13. Version history

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-11 | Initial model card; parity test; threshold sensitivity; inverse and Monte Carlo documented. |

## 14. References

- Ulanowicz, Bondavalli & Egnotovich (1997). *Network analysis of trophic dynamics in South Florida ecosystems.* USGS.
- Dunne, Williams & Martinez (2002). *Network structure and biodiversity loss in food webs: robustness increases with connectance.* Ecology Letters 5:558–567.
- Paine (1969). *A note on trophic complexity and community stability.* American Naturalist 103:91–93.
- Estes & Palmisano (1974). *Sea otters: their role in structuring nearshore communities.* Science 185:1058–1060.
- Memmott, Waser & Price (2004). *Tolerance of pollination networks to species extinctions.* Proc. R. Soc. B 271:2605–2611.
- Allesina & Pascual (2009). *Googling food webs: can an eigenvector measure species' importance for coextinctions?* PLoS Computational Biology 5(9):e1000494.
- Mitchell et al. (2019). *Model cards for model reporting.* FAT* '19.
