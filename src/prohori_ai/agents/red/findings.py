"""Build structured findings from bounded validation results."""

import json
from hashlib import sha256

from prohori_ai.agents.red.evidence import (
    validate_passive_evidence,
)
from prohori_ai.agents.red.models import (
    EvidenceKind,
    EvidenceRecord,
    FindingSeverity,
    HypothesisKind,
    RedFindingStatus,
    SecurityHypothesis,
    StructuredFinding,
    ValidationProposal,
    ValidationResult,
)

_TITLES: dict[HypothesisKind, str] = {
    HypothesisKind.MISSING_SECURITY_HEADER: ("Missing HTTP security header"),
    HypothesisKind.PATH_TRAVERSAL: ("Path traversal"),
    HypothesisKind.PHP_UPLOAD_PROGRESS_RCE: ("PHP upload-progress remote code execution"),
}

_SEVERITIES: dict[HypothesisKind, FindingSeverity] = {
    HypothesisKind.MISSING_SECURITY_HEADER: FindingSeverity.LOW,
    HypothesisKind.PATH_TRAVERSAL: FindingSeverity.HIGH,
    HypothesisKind.PHP_UPLOAD_PROGRESS_RCE: FindingSeverity.CRITICAL,
}


def build_structured_finding(
    *,
    hypothesis: SecurityHypothesis,
    proposal: ValidationProposal,
    passive_evidence: tuple[EvidenceRecord, ...],
    expected_binding: str,
    result: ValidationResult,
) -> StructuredFinding:
    """Validate executor output and construct a deterministic finding."""

    if proposal.asset_id != hypothesis.asset_id:
        raise ValueError(
            "Proposal and hypothesis assets do not match",
        )

    if (
        result.proposal_id != proposal.proposal_id
        or result.asset_id != proposal.asset_id
        or result.hypothesis_id != proposal.hypothesis_id
    ):
        raise ValueError(
            "Validation result does not match the approved proposal",
        )

    if result.binding != expected_binding:
        raise ValueError(
            "Validation result has a different approval binding",
        )

    bound_passive_evidence = validate_passive_evidence(
        asset_id=proposal.asset_id,
        hypothesis=hypothesis,
        evidence=passive_evidence,
    )

    passive_ids = tuple(item.evidence_id for item in bound_passive_evidence)
    passive_digests = tuple(
        item.content_sha256 for item in bound_passive_evidence if item.content_sha256 is not None
    )

    if proposal.evidence_ids != passive_ids or proposal.evidence_digests != passive_digests:
        raise ValueError(
            "Proposal no longer matches passive evidence",
        )

    active_evidence = result.evidence

    if active_evidence.kind is not EvidenceKind.ACTIVE_VALIDATION:
        raise ValueError(
            "Validation result requires active validation evidence",
        )

    if (
        active_evidence.asset_id != proposal.asset_id
        or active_evidence.hypothesis_id != proposal.hypothesis_id
    ):
        raise ValueError(
            "Validation evidence does not match the proposal",
        )

    if active_evidence.collector == "unspecified":
        raise ValueError(
            "Validation evidence collector is unspecified",
        )

    if active_evidence.content_sha256 is None:
        raise ValueError(
            "Validation evidence content digest is missing",
        )

    if active_evidence.evidence_id in passive_ids:
        raise ValueError(
            "Validation evidence duplicates passive evidence",
        )

    status = RedFindingStatus.CONFIRMED if result.confirmed else RedFindingStatus.NOT_CONFIRMED

    severity = _SEVERITIES[hypothesis.kind] if result.confirmed else FindingSeverity.INFORMATIONAL

    evidence_ids = (
        *passive_ids,
        active_evidence.evidence_id,
    )
    evidence_digests = (
        *passive_digests,
        active_evidence.content_sha256,
    )

    finding_id = _finding_id(
        proposal=proposal,
        binding=expected_binding,
        status=status,
        active_digest=active_evidence.content_sha256,
    )

    return StructuredFinding(
        finding_id=finding_id,
        asset_id=proposal.asset_id,
        hypothesis_id=proposal.hypothesis_id,
        proposal_id=proposal.proposal_id,
        validation_kind=proposal.validation_kind,
        status=status,
        severity=severity,
        title=_TITLES[hypothesis.kind],
        summary=result.summary,
        approval_binding=expected_binding,
        evidence_ids=evidence_ids,
        evidence_digests=evidence_digests,
        created_at=result.completed_at,
    )


def _finding_id(
    *,
    proposal: ValidationProposal,
    binding: str,
    status: RedFindingStatus,
    active_digest: str,
) -> str:
    payload = {
        "proposal_id": proposal.proposal_id,
        "binding": binding,
        "status": status.value,
        "active_digest": active_digest,
    }

    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    )

    return sha256(
        canonical.encode("utf-8"),
    ).hexdigest()
