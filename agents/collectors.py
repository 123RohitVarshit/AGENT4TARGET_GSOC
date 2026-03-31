"""
agents/collectors.py — GraphQL evidence collectors for Open Targets and PHAROS.

Each class only fetches and returns the raw API response.
Normalization and scoring happen separately in normalizer.py.
"""

from __future__ import annotations

import logging

import requests

from agents.base import BaseEvidenceCollector

logger = logging.getLogger(__name__)

OT_ENDPOINT = "https://api.platform.opentargets.org/api/v4/graphql"
PHAROS_ENDPOINT = "https://pharos-api.ncats.io/graphql"
REQUEST_TIMEOUT = 30

# We use Open Targets' search endpoint (not target by Ensembl ID) so callers
# only need an HGNC symbol. We fetch top-10 diseases for the normalizer to
# pick the best match against the requested disease string.
_OT_QUERY = """
query SearchTarget($query: String!) {
  search(queryString: $query, entityNames: ["target"], page: {index: 0, size: 1}) {
    hits {
      object {
        ... on Target {
          approvedSymbol
          associatedDiseases(page: {index: 0, size: 10}) {
            rows {
              disease { name }
              score
              datatypeScores { id score }
            }
          }
        }
      }
    }
  }
}
"""

_PHAROS_QUERY = """
query targetDetails($sym: String!) {
  target(q: {sym: $sym}) {
    sym
    tdl
    ligandCounts { name value }
    diseases { name associationCount }
    ligands(top: 20) {
      name
      isdrug
    }
  }
}
"""


class OpenTargetsCollector(BaseEvidenceCollector):
    """Fetches target–disease association data from the Open Targets Platform."""

    def fetch(self, gene: str, disease: str) -> dict:
        logger.info("OpenTargetsCollector: querying gene='%s'", gene)
        response = requests.post(
            OT_ENDPOINT,
            json={"query": _OT_QUERY, "variables": {"query": gene}},
            timeout=REQUEST_TIMEOUT,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        return response.json()


class PharosCollector(BaseEvidenceCollector):
    """Fetches target annotation and druggability data from PHAROS / TCRD."""

    def fetch(self, gene: str, disease: str) -> dict:
        logger.info("PharosCollector: querying gene='%s'", gene)
        response = requests.post(
            PHAROS_ENDPOINT,
            json={"query": _PHAROS_QUERY, "variables": {"sym": gene.upper()}},
            timeout=REQUEST_TIMEOUT,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()

        data = response.json()
        # PHAROS returns HTTP 200 even for unknown genes — target field is null
        if data.get("data", {}).get("target") is None:
            raise ValueError(
                f"Gene '{gene}' not found in PHAROS. "
                "Verify it is a valid HGNC approved symbol."
            )
        return data
