# class RedAgent
from hashlib import sha256

from prohori_ai.agents.red.evidence import collect_passive_evidence
from prohori_ai.agents.red.findings import (
    build_structured_finding,
)
from prohori_ai.agents.red.models import (
    EvidenceRecord,
    ObservedAsset,
    SecurityHypothesis,
    StructuredFinding,
    ValidationProposal,
    ValidationResult,
)
from prohori_ai.agents.red.observation import observe_assets
from prohori_ai.agents.red.ports import (
    AssetObservationPort,
    HypothesisGenerator,
    PassiveEvidencePort,
    PoCCatalogPort,
)
from prohori_ai.agents.red.proposals import propose_validation
from prohori_ai.domain.poc_discovery import Exposure, PoCReviewProposal


class RedAgent:
    def __init__(
        self,
        *,
        asset_observer: AssetObservationPort,
        hypothesis_generator: HypothesisGenerator,
        passive_evidence: PassiveEvidencePort,
        poc_catalog: PoCCatalogPort,
    ) -> None:
        self._asset_observer = asset_observer
        self._hypothesis_generator = hypothesis_generator
        self._passive_evidence = passive_evidence
        self._poc_catalog = poc_catalog

    async def observe(
        self,
    ) -> tuple[ObservedAsset, ...]:
        return await observe_assets(
            self._asset_observer,
        )

    async def hypothesize(
        self,
        asset: ObservedAsset,
    ) -> tuple[SecurityHypothesis, ...]:
        return await self._hypothesis_generator.generate(asset)

    async def collect_evidence(
        self,
        hypothesis: SecurityHypothesis,
    ) -> tuple[EvidenceRecord, ...]:
        return await collect_passive_evidence(
            self._passive_evidence,
            asset_id=hypothesis.asset_id,
            hypothesis=hypothesis,
        )

    def propose(
        self,
        hypothesis: SecurityHypothesis,
        evidence: tuple[EvidenceRecord, ...],
    ) -> ValidationProposal | None:
        return propose_validation(
            hypothesis,
            evidence,
        )

    def interpret_result(
        self,
        *,
        hypothesis: SecurityHypothesis,
        proposal: ValidationProposal,
        passive_evidence: tuple[EvidenceRecord, ...],
        expected_binding: str,
        result: ValidationResult,
    ) -> StructuredFinding:
        """Interpret a result without granting execution authority."""

        return build_structured_finding(
            hypothesis=hypothesis,
            proposal=proposal,
            passive_evidence=passive_evidence,
            expected_binding=expected_binding,
            result=result,
        )

    async def discover_pocs(
        self,
        exposures: tuple[Exposure, ...],
        *,
        allowlisted_asset_ids: frozenset[str],
    ) -> tuple[PoCReviewProposal, ...]:
        proposals: list[PoCReviewProposal] = []

        for exposure in exposures:
            if exposure.asset_id not in allowlisted_asset_ids:
                raise PermissionError("Exposure asset is outside the trusted inventory")

            result = await self._poc_catalog.search(
                exposure.cve_id,
            )
            if result.cve_id != exposure.cve_id:
                raise ValueError("Candidate returned a different CVE")

            for candidate in result.candidates:
                if candidate.cve_id != exposure.cve_id:
                    raise ValueError("Candidate returned for a different CVE")

                identity = f"{exposure.asset_id}|{exposure.cve_id}|{candidate.repository}"
                proposals.append(
                    PoCReviewProposal(
                        proposal_id=sha256(identity.encode()).hexdigest(),
                        asset_id=exposure.asset_id,
                        cve_id=exposure.cve_id,
                        exposure_evidence_id=exposure.evidence_id,
                        candidate=candidate,
                    )
                )

        return tuple(proposals)
