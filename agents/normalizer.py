"""
agents/normalizer.py — Deterministic MCDA scoring logic.

Converts raw Open Targets and PHAROS responses into a unified EvidenceSummary.
All arithmetic is rule-based — no LLM reasoning involved.

Scoring rules:
  Evidence Score (S_E) from Open Targets base score:
    - genetic_association present  →  min(base * 1.2, 1.0)  [genetic boost]
    - text_mining ONLY             →  base * 0.8             [penalty]
    - otherwise                    →  base

  Tractability Score (S_T) from PHAROS TDL:
    Tclin=1.0, Tchem=0.7, Tbio=0.3, Tdark=0.05

  Unified Score: (0.7 * S_E) + (0.3 * S_T)

  Confidence:
    HIGH   → unified >= 0.75 AND genetic boost applied
    MEDIUM → unified >= 0.40
    LOW    → otherwise
"""

from __future__ import annotations

import logging
from typing import Optional

from schemas import (
    AggregatedEvidence,
    ConfidenceLevel,
    EvidenceSource,
    EvidenceSummary,
)

logger = logging.getLogger(__name__)

_TDL_SCORE: dict[str, float] = {
    "Tclin": 1.0,
    "Tchem": 0.7,
    "Tbio":  0.3,
    "Tdark": 0.05,
}

_GENETIC_TYPES = {"genetic_association", "somatic_mutation"}


def _extract_ot_fields(raw_ot: dict, disease: str) -> tuple[float, list[str]]:
    """
    Find the best disease row from OT results and extract its score + evidence types.

    Prefers a row whose disease name contains the query string (case-insensitive).
    Falls back to the highest-scored row if no match is found.
    """
    try:
        hits = raw_ot["data"]["search"]["hits"]
        rows: list[dict] = hits[0]["object"]["associatedDiseases"]["rows"]
    except (KeyError, IndexError, TypeError):
        return 0.0, []

    if not hits or not rows:
        return 0.0, []

    disease_lower = disease.lower()
    best_row = next(
        (r for r in rows if disease_lower in r["disease"]["name"].lower()),
        max(rows, key=lambda r: r["score"]),  # fallback: highest score
    )

    base_score = float(best_row.get("score", 0.0))
    evidence_types = [ds["id"] for ds in best_row.get("datatypeScores", [])]
    return base_score, evidence_types


def _compute_evidence_score(base: float, evidence_types: list[str]) -> tuple[float, bool]:
    """Apply evidence-type weighting to produce S_E and a genetic-boost flag."""
    has_genetic = bool(set(evidence_types) & _GENETIC_TYPES)
    only_text_mining = evidence_types == ["text_mining"]

    if has_genetic:
        return round(min(base * 1.2, 1.0), 4), True
    elif only_text_mining:
        return round(base * 0.8, 4), False
    else:
        return round(base, 4), False


def _extract_pharos_fields(raw_pharos: dict) -> tuple[str, int, list[str]]:
    """Extract TDL, drug count, and drug names from the PHAROS response."""
    try:
        target = raw_pharos["data"]["target"]
        tdl = target.get("tdl") or "Tdark"
        ligand_counts = target.get("ligandCounts") or []

        # PHAROS ligandCounts uses "drug" for approved/marketed drugs
        drug_count = next(
            (int(lc["value"]) for lc in ligand_counts if lc.get("name", "").lower() == "drug"),
            0,
        )

        # Extract names from the drug ligands list (up to 20 fetched by query)
        ligands = target.get("ligands") or []
        drug_names = [
            lg["name"] for lg in ligands
            # PHAROS field name varies by API version: 'isdrug' or 'isDrug'
            if (lg.get("isdrug") or lg.get("isDrug")) and lg.get("name")
        ]
        logger.debug("PHAROS ligands raw sample: %s", ligands[:3])
        logger.debug("PHAROS drug names extracted: %s", drug_names)


        return tdl, drug_count, drug_names
    except (KeyError, TypeError):
        return "Tdark", 0, []




def normalize_and_score(
    gene: str,
    disease: str,
    raw_ot: Optional[dict],
    raw_pharos: Optional[dict],
) -> EvidenceSummary:
    """
    Combine raw OT and PHAROS responses into a single scored EvidenceSummary.
    Handles None inputs gracefully — missing sources default to 0 scores.
    """
    if raw_ot:
        base_ot_score, ot_evidence_types = _extract_ot_fields(raw_ot, disease)
        s_e, genetic_boost = _compute_evidence_score(base_ot_score, ot_evidence_types)
    else:
        base_ot_score, ot_evidence_types, s_e, genetic_boost = 0.0, [], 0.0, False

    if raw_pharos:
        tdl, known_drugs, drug_names = _extract_pharos_fields(raw_pharos)
    else:
        tdl, known_drugs, drug_names = "Tdark", 0, []


    s_t = _TDL_SCORE.get(tdl, 0.05)
    unified = round((0.7 * s_e) + (0.3 * s_t), 4)

    if unified >= 0.75 and genetic_boost:
        confidence = ConfidenceLevel.HIGH
    elif unified >= 0.40:
        confidence = ConfidenceLevel.MEDIUM
    else:
        confidence = ConfidenceLevel.LOW

    logger.info("Score for %s/%s: unified=%.4f confidence=%s", gene, disease, unified, confidence.value)

    return EvidenceSummary(
        gene_id=gene,
        disease=disease,
        source=EvidenceSource.OPEN_TARGETS,
        ot_score=round(base_ot_score, 4),
        ot_evidence_types=ot_evidence_types,
        pharos_tdl=tdl,
        known_drugs_count=known_drugs,
        known_drug_names=drug_names,
        evidence_score=s_e,
        tractability_score=round(s_t, 4),
        unified_score=unified,
        confidence=confidence,
        raw_data={
            "open_targets": raw_ot or {},
            "pharos": raw_pharos or {},
        },
    )



def build_aggregated_evidence(
    gene: str,
    disease: str,
    summary: EvidenceSummary,
    sources_failed: list[str],
) -> AggregatedEvidence:
    """Wrap the EvidenceSummary in an AggregatedEvidence envelope."""
    queried = []
    if summary.raw_data.get("open_targets"):
        queried.append(EvidenceSource.OPEN_TARGETS)
    if summary.raw_data.get("pharos"):
        queried.append(EvidenceSource.PHAROS)

    return AggregatedEvidence(
        gene=gene,
        disease=disease,
        evidence=[summary],
        aggregate_score=summary.unified_score,
        sources_queried=queried,
        sources_failed=sources_failed,
    )
