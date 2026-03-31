"""
schemas.py — Data contracts for the Agent4Target pipeline.

All inter-node data must pass through these Pydantic models.
Changing EvidenceSummary or AggregatedEvidence is a breaking change.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional, TypedDict

from pydantic import BaseModel, Field


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class EvidenceSource(str, Enum):
    OPEN_TARGETS = "open_targets"
    PHAROS = "pharos"
    DEPMAP = "depmap"  # planned: GSoC coding period


class EvidenceSummary(BaseModel):
    """Normalized evidence for a (gene, disease) pair from a single source."""

    gene_id: str
    disease: str
    source: EvidenceSource

    # Open Targets fields
    ot_score: float = Field(default=0.0, ge=0.0, le=1.0)
    ot_evidence_types: list[str] = Field(default_factory=list)

    # PHAROS fields
    pharos_tdl: str = Field(default="Tdark")
    known_drugs_count: int = Field(default=0)
    known_drug_names: list[str] = Field(default_factory=list)


    # Derived scores (computed by normalizer)
    evidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    tractability_score: float = Field(default=0.0, ge=0.0, le=1.0)
    unified_score: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence: ConfidenceLevel = Field(default=ConfidenceLevel.LOW)

    # Reproducibility
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source_version: Optional[str] = None

    # Full API response preserved for auditability — never discard
    raw_data: dict = Field(default_factory=dict)


class AggregatedEvidence(BaseModel):
    """Combined orchestrator output across all agents."""

    gene: str
    disease: str
    evidence: list[EvidenceSummary]
    aggregate_score: float = Field(..., ge=0.0, le=1.0)
    sources_queried: list[EvidenceSource] = Field(default_factory=list)
    sources_failed: list[str] = Field(default_factory=list)
    queried_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AgentState(TypedDict):
    """Shared mutable state passed between LangGraph nodes."""

    gene_symbol: str
    disease_context: str
    raw_open_targets: Optional[dict]
    raw_pharos: Optional[dict]
    normalized_evidence: Optional[str]  # JSON-serialized AggregatedEvidence
    final_report: Optional[str]
