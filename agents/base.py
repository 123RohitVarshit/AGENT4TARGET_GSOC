"""agents/base.py — Abstract interface every evidence collector must implement."""

from abc import ABC, abstractmethod


class BaseEvidenceCollector(ABC):
    """
    Every evidence source (Open Targets, PHAROS, DepMap, …) subclasses this
    and implements fetch(). The orchestrator only calls fetch() — it has no
    knowledge of how a specific agent retrieves or structures its data.
    """

    @abstractmethod
    def fetch(self, gene: str, disease: str) -> dict:
        """
        Fetch the raw API response for the given (gene, disease) pair.

        Returns the unmodified API response dict.
        Raises on hard failure so the orchestrator can degrade gracefully.
        """
        ...
