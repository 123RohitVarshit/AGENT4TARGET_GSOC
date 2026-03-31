# Agent4Target

**A modular, agent-based evidence aggregation toolkit for therapeutic target identification.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![GSoC 2026](https://img.shields.io/badge/GSoC-2026-orange)](https://summerofcode.withgoogle.com/)

> **GSoC 2026 Prototype** | UCSC OSPO | Mentor: Ziheng Duan (UC Irvine)
>
> This repository is the working proof-of-concept for the Agent4Target GSoC project. It demonstrates the core two-source evidence aggregation pipeline (Open Targets + PHAROS) with a fully functional CLI and deterministic scoring.

---

## What Does It Do?

Agent4Target answers a single question that drug discovery researchers ask constantly:

> *"How strong is the evidence that gene X is a therapeutic target for disease Y?"*

It does this by dispatching specialized **evidence collector agents** to query multiple biomedical databases in parallel, normalizing their heterogeneous outputs through a rule-based scoring pipeline, and presenting a unified, interpretable report.

**A single command gives you:**
- An association score from Open Targets (23 integrated evidence sources)
- A druggability classification from PHAROS (Tclin/Tchem/Tbio/Tdark)
- A deterministic MCDA-derived unified score with confidence level
- A breakdown showing exactly which evidence types drove the score and why

---

## Why This Approach?

### The Problem

Therapeutic target evidence is scattered across incompatible databases:
- **Open Targets** — association scores from genetics, clinical trials, literature, somatic mutations
- **PHAROS/TCRD** — druggability levels from the NIH Illuminating the Druggable Genome project
- **DepMap** — CRISPR dependency scores from 1,000+ cancer cell lines *(integrated in GSoC coding period)*

Manually cross-referencing these sources is time-consuming, error-prone, and not reproducible.

### The Solution

- **No LLM reasoning.** Every score is computed from deterministic, documented rules. You can trace any output number back to a specific formula.
- **Modular collectors.** Each data source is an independent agent behind a `BaseEvidenceCollector` interface. Adding DepMap requires one new file and zero changes to the orchestrator.
- **Full auditability.** Every response preserves the complete raw API payload. Any result can be independently re-derived.

---

## Architecture

```
agent4target_poc/
├── schemas.py           # Pydantic models — EvidenceSummary, AggregatedEvidence, AgentState
├── graph.py             # LangGraph StateGraph — 4-node pipeline
├── main.py              # Click CLI entry point
└── agents/
    ├── base.py          # Abstract BaseEvidenceCollector (fetch → raw dict)
    ├── collectors.py    # OpenTargetsCollector + PharosCollector
    ├── normalizer.py    # Deterministic MCDA scoring (S_E, S_T → unified score)
    └── explainer.py     # Rich terminal report renderer
```

### Pipeline

```
CLI Input (gene + disease)
        │
        ▼
┌───────────────────────────────────┐
│        LangGraph StateGraph       │
│                                   │
│  1. collect_open_targets ─────────┼── GraphQL → Open Targets
│  2. collect_pharos ───────────────┼── GraphQL → PHAROS/TCRD
│  3. normalize_and_score ──────────┼── MCDA rules → EvidenceSummary
│  4. explain ──────────────────────┼── serialize → AgentState
└───────────────────────────────────┘
        │
        ▼
  Rich terminal report  (or --json for raw output)
```

If a collector fails (API downtime, unknown gene, network error), it returns `None` for its raw field. The normalizer defaults that source's contribution to 0 rather than crashing.

---

## Scoring Methodology

All arithmetic is deterministic and documented. No learned parameters. No LLM calls.

### Step 1 — Evidence Score (S_E) from Open Targets

```
base = Open Targets association score for the best-matching disease row

genetic_association or somatic_mutation present:
    S_E = min(base × 1.2, 1.0)   ← genetic evidence boosted (higher causal reliability)

text_mining only:
    S_E = base × 0.8             ← penalised (co-occurrence ≠ causation)

otherwise:
    S_E = base
```

**Why:** Genetic perturbation evidence (GWAS, knockout screens) is the most direct causal signal. Text mining co-occurrence is weakest. The multipliers encode this biological knowledge.

### Step 2 — Tractability Score (S_T) from PHAROS

| TDL | Meaning | S_T |
|-----|---------|-----|
| `Tclin` | Has approved drugs | **1.00** |
| `Tchem` | Has active small-molecule ligands | **0.70** |
| `Tbio` | Studied, some functional data | **0.30** |
| `Tdark` | Virtually unstudied | **0.05** |

### Step 3 — Unified Score

```
Unified = (0.7 × S_E) + (0.3 × S_T)
```

Biological evidence (70%) outweighs tractability (30%) — the primary question is causal link, not whether the gene has drugs yet.

### Step 4 — Confidence Level

| Condition | Confidence |
|-----------|-----------|
| Unified ≥ 0.75 **AND** genetic boost applied | **HIGH** |
| Unified ≥ 0.40 | **MEDIUM** |
| Otherwise | **LOW** |

HIGH requires both a strong score *and* genetic evidence — chemical tractability alone cannot push a target to HIGH.

---

## Reading the Output

### Terminal Report (default)

```
╭─────────────────────────────────────────────────────────────────────────────╮
│                                                                             │
│  Agent4Target Evidence Report                                               │
│  Gene: EGFR  Disease: lung cancer                                           │
│                                                                             │
╰─────────────────────────────────────────────────────────────────────────────╯
╭──────────────────────────── Aggregate Score ────────────────────────────────╮
│  ● Confidence: HIGH                                                         │
│  Unified Score:  0.944  (94%)                                               │
│  [████████████████████████████░░] 94%                                       │
│                                                                             │
│  Formula: (0.7 × 0.919) + (0.3 × 1.000)                                    │
╰─────────────────────────────────────────────────────────────────────────────╯
                              Evidence Breakdown
╭───────────────────────────┬──────────────────┬──────────────┬──────────────╮
│ Dimension                 │ Value            │ Source       │ Notes        │
├───────────────────────────┼──────────────────┼──────────────┼──────────────┤
│ OT Association Score      │ 0.7663           │ Open Targets │ Strong       │
│ Evidence Types            │ genetic_assoc,   │ Open Targets │ Genetic      │
│                           │ somatic_mutation,│              │ evidence     │
│                           │ clinical, ...    │              │ present      │
│ Evidence Score (S_E)      │ 0.9195           │ Normalizer   │ Boosted from │
│                           │                  │              │ 0.766        │
│ Target Dev Level (TDL)    │ Tclin            │ PHAROS       │ Approved     │
│                           │                  │              │ drugs exist  │
│ Known Approved Drugs      │ 26               │ PHAROS       │              │
│ Tractability Score (S_T)  │ 1.0000           │ Normalizer   │ From Tclin   │
╰───────────────────────────┴──────────────────┴──────────────┴──────────────╯
╭──────────────────────────────── Provenance ─────────────────────────────────╮
│  Sources queried:  open_targets  pharos                                     │
│  Queried at:       2026-03-31 12:28:17 UTC                                  │
╰─────────────────────────────────────────────────────────────────────────────╯
```

### Field Reference

| Field | What it tells you |
|-------|------------------|
| **Confidence** | `HIGH / MEDIUM / LOW` — see rules above. HIGH means strong score *and* genetic evidence. |
| **Unified Score** | Weighted aggregate (0–1). ≥0.75 = strong candidate; 0.4–0.75 = supporting evidence; <0.4 = weak or dark target. |
| **Formula line** | Exact S_E and S_T inputs — every number is traceable to its source. |
| **OT Association Score** | Raw score from Open Targets before any adjustment. |
| **Evidence Types** | `genetic_association` = GWAS/rare variants. `somatic_mutation` = cancer mutations. `clinical` = clinical trial data. `literature` = text mining (lowest weight). |
| **Evidence Score (S_E)** | OT score after type-weighting. "Boosted" = genetic evidence present. "Penalised" = text-mining only. |
| **Target Dev Level (TDL)** | PHAROS druggability class. `Tclin` has approved drugs; `Tdark` is virtually unstudied. |
| **Known Approved Drugs** | Count of marketed drugs from PHAROS (source of truth for drug count). |
| **Tractability Score (S_T)** | Numerical conversion of TDL used in the scoring formula. |

### JSON Output (`--json`)

The `--json` flag emits the complete `AggregatedEvidence` object including full raw API payloads from both sources under `raw_data`. This is designed for pipeline integration and auditability — any score can be re-derived from the preserved raw response without a second API call.

```bash
python main.py query EGFR --disease "lung cancer" --json | python -m json.tool
```

---

## Installation

**Requirements:** Python 3.10+, `uv` (recommended)

```bash
# Clone
git clone https://github.com/123RohitVarshit/AGENT4TARGET_GSOC.git
cd AGENT4TARGET_GSOC

# Create environment
uv venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate  # Linux / macOS

# Install dependencies
uv pip install -r requirements.txt
```

---

## Usage

### Query a target

```bash
python main.py query EGFR --disease "lung cancer"
```

### Raw JSON output (for downstream pipelines)

```bash
python main.py query EGFR --disease "lung cancer" --json
```

### Debug logging

```bash
python main.py query EGFR --disease "lung cancer" --log-level DEBUG
```

### More examples

```bash
# Alzheimer's — classic amyloid precursor protein
python main.py query APP --disease "alzheimer disease"

# BRCA1 in breast cancer
python main.py query BRCA1 --disease "breast cancer"

# Tumour suppressor in colorectal cancer
python main.py query TP53 --disease "colorectal cancer"

# LDL-cholesterol pathway target
python main.py query PCSK9 --disease "cardiovascular disease"

# Dark target — expect LOW confidence, Tdark TDL
python main.py query OBSCN --disease "cardiomyopathy"
```

---

## Example Results

| Gene | Disease | Unified Score | Confidence | Interpretation |
|------|---------|:---:|:---:|---|
| EGFR | lung cancer | ~0.94 | HIGH | Multiple approved inhibitors (erlotinib, osimertinib); strong somatic mutation + clinical evidence |
| APP | alzheimer disease | ~0.97 | HIGH | Amyloid precursor protein; decades of genetic association evidence; Tclin in PHAROS |
| BRCA1 | breast cancer | ~0.85+ | HIGH | GWAS + somatic mutation evidence; PARP inhibitor therapeutic axis |
| PCSK9 | cardiovascular disease | ~0.80+ | HIGH | Validated LDL target; approved monoclonal antibodies (alirocumab, evolocumab) |
| OBSCN | cardiomyopathy | <0.40 | LOW | Poorly studied obscurin gene; Tdark / Tbio in PHAROS; limited evidence |

---

## Extending Agent4Target

Adding a new evidence source requires one file and ~30 lines:

```python
# agents/my_new_source.py
from agents.base import BaseEvidenceCollector

class MySourceCollector(BaseEvidenceCollector):
    def fetch(self, gene: str, disease: str) -> dict:
        # Query your API and return the raw response dict
        response = requests.get(f"https://myapi.org/gene/{gene}")
        response.raise_for_status()
        return response.json()
```

Then add one node to `graph.py`:

```python
from agents.my_new_source import MySourceCollector
_my_collector = MySourceCollector()

def node_collect_my_source(state: AgentState) -> dict:
    try:
        return {"raw_my_source": _my_collector.fetch(state["gene_symbol"], state["disease_context"])}
    except Exception as exc:
        logger.warning("MySource failed: %s", exc)
        return {"raw_my_source": None}
```

Then add the node to the `StateGraph` in `build_graph()` and update `normalizer.py` to handle the new raw field. **Zero other files change.**

---

## GSoC Coding Period Roadmap

This prototype covers two sources. The full 350-hour project extends to three sources across four phases:

| Phase | Timeline | Deliverable |
|-------|----------|-------------|
| **Phase 1** | Weeks 1–2 | `DepMapCollector` — CRISPR dependency scores via Parquet + DuckDB |
| **Phase 2** | Weeks 3–4 | Calibrated scoring, confidence intervals, gene ID normalization |
| **Phase 3** | Weeks 5–6 | `ExplainAgent` CLI command, batch mode, Jupyter notebooks |
| **Phase 4** | Weeks 7–8 | Benchmarking against approved drug target sets, full documentation |

### DepMap Integration Design (Phase 1)

```
depmap-downloader (MIT)
    → versioned CRISPRGeneEffect.csv (pinned release, e.g. 25Q2)
    → filter AchillesCommonEssentialControls.csv  (remove pan-essential genes)
    → compute per-gene: mean_effect, selectivity_score, n_dependent_lines
    → convert to Parquet (~300MB full, ~5MB gene_summary index)
    → DepMapCollector queries gene_summary.parquet via DuckDB (<1ms)
```

This means DepMap queries are sub-millisecond (Parquet + DuckDB) vs ~3 seconds for live API calls, and are fully versioned and reproducible.

---

## Data Sources

| Source | Endpoint | What it contributes |
|--------|----------|---------------------|
| **Open Targets** | `https://api.platform.opentargets.org/api/v4/graphql` | Association scores from 23 evidence types; genetic, clinical, somatic, literature |
| **PHAROS / TCRD** | `https://pharos-api.ncats.io/graphql` | Target Development Level (TDL); druggability classification from 79 sources |
| **DepMap** *(planned)* | `https://depmap.org/portal/` | CRISPR gene effect scores across 1,000+ cancer cell lines |

---

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `pydantic` | ≥2.0 | Schema validation and typed data contracts |
| `langgraph` | ≥0.2 | Pipeline orchestration via StateGraph |
| `langchain-core` | — | Required by LangGraph |
| `requests` | — | HTTP client for GraphQL API calls |
| `click` | — | CLI framework |
| `rich` | — | Terminal report formatting |

---

## References

| Resource | Link |
|----------|------|
| Agent4Target GSoC project page | https://ucsc-ospo.github.io/project/osre26/uci/agent4target/ |
| Open Targets Platform | https://platform.opentargets.org |
| Open Targets GraphQL Playground | https://platform.opentargets.org/api/playground |
| PHAROS / TCRD | https://pharos.nih.gov |
| PHAROS GraphQL API | https://pharos-api.ncats.io/graphql |
| DepMap Portal | https://depmap.org/portal |
| depmap-downloader (MIT) | https://github.com/cthoyt/depmap-downloader |
| LangGraph documentation | https://langchain-ai.github.io/langgraph/ |

---

*Agent4Target PoC — GSoC 2026 | UCSC OSPO | Rohit Rajendra Chiluka*
