"""
agents/explainer.py — Rich terminal report renderer.

Converts an AggregatedEvidence object into a structured CLI report.
Every annotation is derived directly from typed fields — no LLM free-text.
"""

from __future__ import annotations

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from schemas import AggregatedEvidence, ConfidenceLevel, EvidenceSummary

console = Console()

_CONFIDENCE_STYLE = {
    ConfidenceLevel.HIGH:   "bold green",
    ConfidenceLevel.MEDIUM: "bold yellow",
    ConfidenceLevel.LOW:    "bold red",
}

_CONFIDENCE_ICON = {
    ConfidenceLevel.HIGH:   "●",
    ConfidenceLevel.MEDIUM: "◐",
    ConfidenceLevel.LOW:    "○",
}

_TDL_DESCRIPTION = {
    "Tclin": "Approved drugs exist — highest confidence",
    "Tchem": "Active ligands exist — good tractability",
    "Tbio":  "Some functional data — limited tractability",
    "Tdark": "Virtually unstudied — dark target",
}


def render_report(aggregated: AggregatedEvidence) -> str:
    """
    Print a structured evidence report to the terminal.
    Returns a plain-text summary string stored in AgentState.final_report.
    """
    summary: EvidenceSummary = aggregated.evidence[0]
    confidence = summary.confidence
    style = _CONFIDENCE_STYLE[confidence]
    icon = _CONFIDENCE_ICON[confidence]

    # Header
    header = Text()
    header.append("Agent4Target Evidence Report\n", style="bold cyan")
    header.append("Gene: ", style="dim")
    header.append(f"{aggregated.gene}  ", style="bold white")
    header.append("Disease: ", style="dim")
    header.append(aggregated.disease, style="bold white")
    console.print(Panel(header, border_style="cyan", padding=(1, 2)))

    # Aggregate score panel
    score_pct = int(summary.unified_score * 100)
    bar = _score_bar(summary.unified_score)
    score_text = Text()
    score_text.append(f"{icon} Confidence: ", style="dim")
    score_text.append(f"{confidence.value.upper()}\n", style=style)
    score_text.append("Unified Score:  ", style="dim")
    score_text.append(f"{summary.unified_score:.3f}  ({score_pct}%)\n", style="bold white")
    score_text.append(f"{bar}\n\n", style="green")
    score_text.append(
        f"Formula: (0.7 × {summary.evidence_score:.3f}) + (0.3 × {summary.tractability_score:.3f})",
        style="dim italic",
    )
    console.print(Panel(score_text, title="[bold]Aggregate Score[/bold]", border_style="green", padding=(0, 2)))

    # Evidence breakdown table
    table = Table(
        title="Evidence Breakdown",
        box=box.ROUNDED,
        border_style="blue",
        show_lines=True,
        padding=(0, 1),
    )
    table.add_column("Dimension", style="bold", no_wrap=True)
    table.add_column("Value", justify="right")
    table.add_column("Source", style="dim")
    table.add_column("Notes", style="italic dim")

    table.add_row(
        "OT Association Score", f"{summary.ot_score:.4f}", "Open Targets",
        _ot_note(summary.ot_score),
    )
    table.add_row(
        "Evidence Types",
        ", ".join(summary.ot_evidence_types) or "—",
        "Open Targets",
        _evidence_types_note(summary.ot_evidence_types),
    )
    table.add_row(
        "Evidence Score (S_E)", f"[bold]{summary.evidence_score:.4f}[/bold]", "Normalizer",
        _se_note(summary.ot_score, summary.evidence_score),
    )
    table.add_row(
        "Target Dev Level (TDL)", summary.pharos_tdl, "PHAROS",
        _TDL_DESCRIPTION.get(summary.pharos_tdl, "Unknown TDL"),
    )
    table.add_row(
        "Known Approved Drugs", str(summary.known_drugs_count), "PHAROS",
        "Approved drugs targeting this gene" if summary.known_drugs_count else "No approved drugs found",
    )
    if summary.known_drug_names:
        # Show names inline; note query fetches top-10 so count may exceed names shown
        names_str = ", ".join(summary.known_drug_names)
        footnote = f"(showing top {len(summary.known_drug_names)} of {summary.known_drugs_count})" if summary.known_drugs_count > len(summary.known_drug_names) else ""
        table.add_row(
            "  ↳ Drug Names",
            names_str,
            "PHAROS",
            footnote,
        )

    table.add_row(
        "Tractability Score (S_T)", f"[bold]{summary.tractability_score:.4f}[/bold]", "Normalizer",
        f"Derived from TDL={summary.pharos_tdl}",
    )
    console.print(table)

    # Provenance
    meta = Text()
    meta.append("Sources queried:  ", style="dim")
    meta.append("  ".join(s.value for s in aggregated.sources_queried) or "none", style="cyan")
    if aggregated.sources_failed:
        meta.append("\nSources failed:   ", style="dim")
        meta.append("  ".join(aggregated.sources_failed), style="red")
    meta.append("\nQueried at:       ", style="dim")
    meta.append(aggregated.queried_at.strftime("%Y-%m-%d %H:%M:%S UTC"), style="white")
    console.print(Panel(meta, title="[bold]Provenance[/bold]", border_style="dim", padding=(0, 2)))

    return (
        f"Gene: {aggregated.gene} | Disease: {aggregated.disease}\n"
        f"Unified Score: {summary.unified_score:.3f} | Confidence: {confidence.value.upper()}\n"
        f"OT Score: {summary.ot_score:.3f} | Evidence Types: {', '.join(summary.ot_evidence_types) or 'none'}\n"
        f"PHAROS TDL: {summary.pharos_tdl} | Known Drugs: {summary.known_drugs_count}"
    )


def _score_bar(score: float, width: int = 30) -> str:
    filled = int(score * width)
    return f"[{'█' * filled}{'░' * (width - filled)}] {score:.0%}"


def _ot_note(score: float) -> str:
    if score >= 0.6:
        return "Strong OT association"
    elif score >= 0.3:
        return "Moderate OT association"
    return "Weak OT association"


def _evidence_types_note(types: list[str]) -> str:
    if not types:
        return "No evidence types reported"
    if {"genetic_association", "somatic_mutation"} & set(types):
        return "Genetic evidence present (high reliability)"
    if "known_drug" in types:
        return "Drug evidence present"
    if types == ["text_mining"]:
        return "Text mining only (penalised)"
    return f"{len(types)} evidence type(s)"


def _se_note(base: float, s_e: float) -> str:
    if s_e > base:
        return f"Boosted from {base:.3f} (genetic evidence)"
    elif s_e < base:
        return f"Penalised from {base:.3f} (text-mining only)"
    return "No adjustment applied"
