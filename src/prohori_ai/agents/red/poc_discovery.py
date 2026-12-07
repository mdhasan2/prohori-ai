"""Review-only Red Agent discovery with a reproducible result digest."""

import json
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from typing import Protocol

from prohori_ai.domain.common import utc_now
from prohori_ai.domain.poc_discovery import (
    DiscoveryReview,
    Exposure,
    PoCCandidate,
    PoCReviewProposal,
    PoCSearchResult,
)


class PoCCatalogPort(Protocol):
    async def search(self, cve_id: str) -> PoCSearchResult: ...


class RedPoCDiscoveryAgent:
    def __init__(self, catalog: PoCCatalogPort, clock: Callable[[], datetime] = utc_now) -> None:
        self._catalog = catalog
        self._clock = clock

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

        by_repository: dict[str, PoCCandidate] = {}

        for candidate in result.candidates:
            if candidate.cve_id != exposure.cve_id:
                raise ValueError("Candidate returned for a different CVE")
            if candidate.source_url != (f"https://github.com/{candidate.repository}"):
                raise ValueError("Candidate source URL does not match repository")

            previous = by_repository.get(candidate.repository)
            if previous is not None and previous != candidate:
                raise ValueError("Conflicting metadata for one repository")

            by_repository[candidate.repository] = candidate

        ordered = tuple(by_repository[name] for name in sorted(by_repository))

        proposals = tuple(
            PoCReviewProposal(
                proposal_id=sha256(
                    (
                        f"{exposure.asset_id}|{exposure.cve_id}|"
                        f"{exposure.evidence_id}|{candidate.repository}"
                    ).encode()
                ).hexdigest(),
                asset_id=exposure.asset_id,
                cve_id=exposure.cve_id,
                exposure_evidence_id=exposure.evidence_id,
                candidate=candidate,
            )
            for candidate in ordered
        )

        snapshot_payload = {
            "exposure": exposure.model_dump(mode="json"),
            "candidates": [candidate.model_dump(mode="json") for candidate in ordered],
            "search_complete": result.complete,
        }
        canonical = json.dumps(
            snapshot_payload,
            sort_keys=True,
            separators=(",", ":"),
        )
        digest = sha256(canonical.encode("utf-8")).hexdigest()

        return DiscoveryReview(
            exposure=exposure,
            proposals=proposals,
            search_complete=result.complete,
            captured_at=self._clock(),
            snapshot_sha256=digest,
        )

    @staticmethod
    def select(
        reveiw: DiscoveryReview,
        *,
        proposal_id: str,
        snapshot_sha256: str,
    ) -> PoCReviewProposal:
        if reveiw.snapshot_sha256 != snapshot_sha256:
            raise ValueError("Discovery snapshot changed; search again")

        selected = next(
            (proposal for proposal in reveiw.proposals if proposal.proposal_id == proposal_id),
            None,
        )
        if selected is None:
            raise ValueError("Proposal is absent from this discovery snapshot")
        if selected.asset_id != reveiw.exposure.asset_id:
            raise ValueError("Proposal asset does not match the exposure")
        if selected.cve_id != reveiw.exposure.cve_id:
            raise ValueError("Proposal CVE does not match the exposure")
        if selected.exposure_evidence_id != reveiw.exposure.evidence_id:
            raise ValueError("Proposal evidence does not match the exposure")

        return selected
