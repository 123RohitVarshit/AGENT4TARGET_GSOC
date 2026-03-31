"""
main.py — CLI entry point for Agent4Target.

Usage:
    python main.py query EGFR --disease "lung cancer"
    python main.py query BRCA1 --disease "breast cancer" --json
    python main.py query TP53 --disease "colorectal cancer" --log-level DEBUG
"""

from __future__ import annotations

import json
import logging
import sys

import click
from rich.console import Console
from rich.text import Text

from agents.explainer import render_report
from graph import app
from schemas import AggregatedEvidence

console = Console()


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.WARNING),
        format="%(levelname)-8s %(name)s — %(message)s",
        stream=sys.stderr,
    )


@click.group()
@click.version_option("0.1.0", prog_name="agent4target")
def cli() -> None:
    """Agent4Target — Evidence aggregation toolkit for drug target identification."""


@cli.command()
@click.argument("gene")
@click.option("--disease", "-d", required=True, help="Disease context, e.g. 'lung cancer'")
@click.option("--json", "output_json", is_flag=True, default=False, help="Output raw JSON")
@click.option(
    "--log-level",
    default="WARNING",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    show_default=True,
    help="Logging verbosity",
)
def query(gene: str, disease: str, output_json: bool, log_level: str) -> None:
    """Query evidence for GENE in the context of a DISEASE."""
    _configure_logging(log_level)

    initial_state = {
        "gene_symbol": gene.upper(),
        "disease_context": disease,
        "raw_open_targets": None,
        "raw_pharos": None,
        "normalized_evidence": None,
        "final_report": None,
    }

    if not output_json:
        console.print()
        _print_banner(gene.upper(), disease)
        console.print()

    try:
        # Run the pipeline under the spinner.
        # render_report() is called AFTER this block so Rich panels never
        # draw inside an active Live/spinner context (which corrupts output).
        with console.status(
            f"[cyan]Querying Open Targets + PHAROS for "
            f"[bold]{gene.upper()}[/bold] / [bold]{disease}[/bold]…[/cyan]",
            spinner="dots",
        ):
            final_state = app.invoke(initial_state)
    except Exception as exc:
        console.print(f"\n[red bold]Pipeline error:[/red bold] {exc}")
        raise SystemExit(1) from exc

    console.print()

    if output_json:
        normalized = final_state.get("normalized_evidence")
        click.echo(normalized if normalized else json.dumps({"error": "no evidence returned"}))
    else:
        final_report_json = final_state.get("final_report", "")
        if final_report_json:
            aggregated = AggregatedEvidence.model_validate_json(final_report_json)
            render_report(aggregated)
        else:
            console.print("[yellow]Warning: no report was generated.[/yellow]")


def _print_banner(gene: str, disease: str) -> None:
    t = Text()
    t.append("▶ Agent4Target  ", style="bold cyan")
    t.append("v0.1.0  ", style="dim")
    t.append(f"| {gene}", style="bold white")
    t.append(" ×  ", style="dim")
    t.append(disease, style="bold white")
    console.print(t)


if __name__ == "__main__":
    cli()
