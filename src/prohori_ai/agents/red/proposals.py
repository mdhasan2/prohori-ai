import json
from hashlib import sha256

from prohori_ai.agents.red.evidence import (
    validate_passive_evidence,
)
from prohori_ai.agents.red.models import (
    EvidenceRecord,
    HypothesisKind,
    HypothesisStatus,
    SecurityHypothesis,
    ValidationKind,
    ValidationProposal,
)

_PROPOSAL_RULES: dict[
    HypothesisKind,
    tuple[
        ValidationKind,
        str,
        str,
    ],
] = {
    HypothesisKind.MISSING_SECURITY_HEADER: (
        ValidationKind.CHECK_RESPONSE_HEADER,
        "active_validation",
        (
            "Bound passive evidence supports a controlled response-header "
            "validation against the same allowlisted asset."
        ),
    ),
    HypothesisKind.PATH_TRAVERSAL: (
        ValidationKind.CHECK_PATH_TRAVERSAL,
        "active_validation",
        (
            "Bound passive evidence supports a controlled path-traversal "
            "validation against the same allowlisted asset."
        ),
    ),
    HypothesisKind.PHP_UPLOAD_PROGRESS_RCE: (
        ValidationKind.CHECK_PHP_UPLOAD_PROGRESS_RCE,
        "php_upload_progress_validation",
        (
            "Bound passive evidence supports a separately authorized PHP "
            "upload-progress validation against a registered local lab."
        ),
    ),
}


def propose_validation(
    hypothesis: SecurityHypothesis,
    evidence: tuple[EvidenceRecord, ...],
) -> ValidationProposal | None:
    """Propose a typed action without authorizing or executing it."""

    if hypothesis.status not in {
        HypothesisStatus.PROPOSED,
        HypothesisStatus.SUPPORTED,
    }:
        return None

    rule = _PROPOSAL_RULES.get(
        hypothesis.kind,
    )

    if rule is None:
        return None

    bound_evidence = validate_passive_evidence(
        asset_id=hypothesis.asset_id,
        hypothesis=hypothesis,
        evidence=evidence,
    )

    if not bound_evidence:
        return None

    validation_kind, capability, rationale = rule

    evidence_ids = tuple(item.evidence_id for item in bound_evidence)

    evidence_digests = tuple(
        item.content_sha256 for item in bound_evidence if item.content_sha256 is not None
    )

    proposal_id = _proposal_id(
        hypothesis=hypothesis,
        validation_kind=validation_kind,
        capability=capability,
        rationale=rationale,
        evidence=bound_evidence,
    )

    return ValidationProposal(
        proposal_id=proposal_id,
        asset_id=hypothesis.asset_id,
        hypothesis_id=hypothesis.hypothesis_id,
        validation_kind=validation_kind,
        requested_capability=capability,
        rationale=rationale,
        evidence_ids=evidence_ids,
        evidence_digests=evidence_digests,
    )


def _proposal_id(
    *,
    hypothesis: SecurityHypothesis,
    validation_kind: ValidationKind,
    capability: str,
    rationale: str,
    evidence: tuple[EvidenceRecord, ...],
) -> str:
    payload = {
        "asset_id": hypothesis.asset_id,
        "hypothesis_id": hypothesis.hypothesis_id,
        "hypothesis_kind": hypothesis.kind.value,
        "validation_kind": validation_kind.value,
        "requested_capability": capability,
        "rationale": rationale,
        "evidence": [
            {
                "evidence_id": item.evidence_id,
                "content_sha256": item.content_sha256,
            }
            for item in evidence
        ],
    }

    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    )

    return sha256(
        canonical.encode("utf-8"),
    ).hexdigest()
