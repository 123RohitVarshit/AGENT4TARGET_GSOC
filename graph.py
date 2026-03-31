"""
graph.py — LangGraph workflow for Agent4Target.

Pipeline (linear):
  collect_open_targets → collect_pharos → normalize_and_score → explain → END

Nodes are pure functions. If a collector fails, it returns None for its raw
field — the normalizer handles None inputs without crashing the pipeline.
"""

from __future__ import annotations

import logging

from langgraph.graph import END, StateGraph

from agents.collectors import OpenTargetsCollector, PharosCollector
from agents.normalizer import build_aggregated_evidence, normalize_and_score
from schemas import AgentState

logger = logging.getLogger(__name__)

_ot_collector = OpenTargetsCollector()
_pharos_collector = PharosCollector()


def node_collect_open_targets(state: AgentState) -> dict:
    gene, disease = state["gene_symbol"], state["disease_context"]
    try:
        return {"raw_open_targets": _ot_collector.fetch(gene, disease)}
    except Exception as exc:
        logger.warning("OpenTargets fetch failed for '%s': %s", gene, exc)
        return {"raw_open_targets": None}


def node_collect_pharos(state: AgentState) -> dict:
    gene, disease = state["gene_symbol"], state["disease_context"]
    try:
        return {"raw_pharos": _pharos_collector.fetch(gene, disease)}
    except Exception as exc:
        logger.warning("PHAROS fetch failed for '%s': %s", gene, exc)
        return {"raw_pharos": None}


def node_normalize_and_score(state: AgentState) -> dict:
    gene = state["gene_symbol"]
    disease = state["disease_context"]
    raw_ot = state.get("raw_open_targets")
    raw_pharos = state.get("raw_pharos")

    sources_failed = []
    if raw_ot is None:
        sources_failed.append("open_targets")
    if raw_pharos is None:
        sources_failed.append("pharos")

    summary = normalize_and_score(gene, disease, raw_ot, raw_pharos)
    aggregated = build_aggregated_evidence(gene, disease, summary, sources_failed)

    return {"normalized_evidence": aggregated.model_dump_json(indent=2)}


def node_explain(state: AgentState) -> dict:
    # Pass the JSON through; main.py renders the report after the spinner exits
    return {"final_report": state.get("normalized_evidence", "")}


def build_graph() -> StateGraph:
    workflow = StateGraph(AgentState)
    workflow.add_node("collect_open_targets", node_collect_open_targets)
    workflow.add_node("collect_pharos", node_collect_pharos)
    workflow.add_node("normalize_and_score", node_normalize_and_score)
    workflow.add_node("explain", node_explain)

    workflow.set_entry_point("collect_open_targets")
    workflow.add_edge("collect_open_targets", "collect_pharos")
    workflow.add_edge("collect_pharos", "normalize_and_score")
    workflow.add_edge("normalize_and_score", "explain")
    workflow.add_edge("explain", END)

    return workflow.compile()


app = build_graph()
