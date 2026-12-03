from hashlib import sha256
from typing import Protocol

from prohori_ai.domain.poc_discovery import (
    DiscoveryReview,
    Exposure,
    PoCReviewProposal,
    PoCSearchResult,
)


class PoCCatalogPort(Protocol):
    async def search(self, cve_id: str) -> PoCSearchResult: ...


class RedPoCDiscoveryAgent:
    def __init__(self, catalog: PoCCatalogPort) -> None:
        self._catalog = catalog

    async def discover(
        self,
        exposure: Exposure,
        *,
        allowlisted_asset_ids: frozenset[str],
    ) -> DiscoveryReview:
        if exposure.asset_id not in allowlisted_asset_ids:
            raise PermissionError("Exposure asset is outside trusted inventory")

        result = await self._catalog.search(exposure.cve_id)
        if result.cve_id != exposure.cve_id:
            raise ValueError("Catalog returned a different CVE")

        proposals: list[PoCReviewProposal] = []
        seen: set[str] = set()

        for candidate in result.candidates:
            if candidate.cve_id != exposure.cve_id:
                raise ValueError("Candidate returned for a different CVE")
            if candidate.repository in seen:
                continue
            seen.add(candidate.repository)

            identity = (
                f"{exposure.asset_id}|{exposure.cve_id}|"
                f"{exposure.evidence_id}|{candidate.repository}"
            )
            proposals.append(
                PoCReviewProposal(
                    proposal_id=sha256(identity.encode()).hexdigest(),
                    asset_id=exposure.asset_id,
                    cve_id=exposure.cve_id,
                    exposure_evidence_id=exposure.evidence_id,
                    candidate=candidate,
                )
            )

        return DiscoveryReview(
            exposure=exposure,
            proposals=tuple(proposals),
            search_complete=result.complete,
        )
