from datetime import UTC, datetime
from hashlib import sha256

import pytest

from prohori_ai.agents.red.models import (
    EvidenceKind,
    EvidenceRecord,
    HypothesisKind,
    HypothesisStatus,
    SecurityHypothesis,
    ValidationKind,
)
from prohori_ai.agents.red.proposals import (
    propose_validation,
)


def hypothesis(
    kind: HypothesisKind,
    *,
    status: HypothesisStatus = HypothesisStatus.PROPOSED,
) -> SecurityHypothesis:
    return SecurityHypothesis(
        hypothesis_id=f"hyp-{kind.value}",
        asset_id="lab-api",
        kind=kind,
        rationale="Create a bounded and falsifiable security hypothesis.",
        status=status,
    )


def evidence_for(
    item: SecurityHypothesis,
    *,
    kind: EvidenceKind = EvidenceKind.PASSIVE_HTTP_METADATA,
    asset_id: str | None = None,
) -> EvidenceRecord:
    summary = f"Passive evidence for {item.kind.value}"

    return EvidenceRecord(
        evidence_id=f"evidence-{item.kind.value}",
        asset_id=asset_id or item.asset_id,
        hypothesis_id=item.hypothesis_id,
        kind=kind,
        source="registered_passive_tool",
        summary=summary,
        collected_at=datetime(
            2026,
            12,
            15,
            12,
            0,
            tzinfo=UTC,
        ),
        collector="registered_passive_tool",
        content_sha256=sha256(
            summary.encode("utf-8"),
        ).hexdigest(),
    )


@pytest.mark.parametrize(
    (
        "hypothesis_kind",
        "validation_kind",
        "capability",
    ),
    [
        (
            HypothesisKind.MISSING_SECURITY_HEADER,
            ValidationKind.CHECK_RESPONSE_HEADER,
            "active_validation",
        ),
        (
            HypothesisKind.PATH_TRAVERSAL,
            ValidationKind.CHECK_PATH_TRAVERSAL,
            "active_validation",
        ),
        (
            HypothesisKind.PHP_UPLOAD_PROGRESS_RCE,
            ValidationKind.CHECK_PHP_UPLOAD_PROGRESS_RCE,
            "php_upload_progress_validation",
        ),
    ],
)
def test_propose_validatoin_maps_supported_hypotheses(
    hypothesis_kind: HypothesisKind,
    validation_kind: ValidationKind,
    capability: str,
) -> None:
    item = hypothesis(hypothesis_kind)
    evidence = evidence_for(item)

    proposal = propose_validation(
        item,
        (evidence,),
    )

    assert proposal is not None
    assert proposal.validation_kind is validation_kind
    assert proposal.requested_capability == capability
    assert proposal.asset_id == item.asset_id
    assert proposal.hypothesis_id == item.hypothesis_id
    assert proposal.evidence_ids == (evidence.evidence_id,)
    assert proposal.evidence_digests == (evidence.content_sha256,)


def test_proposal_id_is_deterministic() -> None:
    item = hypothesis(
        HypothesisKind.PATH_TRAVERSAL,
    )
    evidence = evidence_for(item)

    first = propose_validation(
        item,
        (evidence,),
    )
    second = propose_validation(
        item,
        (evidence,),
    )

    assert first is not None
    assert second is not None
    assert first == second
    assert len(first.proposal_id) == 64


def test_proposal_requires_evidence() -> None:
    item = hypothesis(
        HypothesisKind.PATH_TRAVERSAL,
    )

    assert (
        propose_validation(
            item,
            (),
        )
        is None
    )


def test_proposal_rejects_mismatched_evidence() -> None:
    item = hypothesis(
        HypothesisKind.PATH_TRAVERSAL,
    )
    evidence = evidence_for(
        item,
        asset_id="other-api",
    )

    with pytest.raises(
        ValueError,
        match="different asset",
    ):
        propose_validation(
            item,
            (evidence,),
        )


def test_proposal_rejects_active_evidence() -> None:
    item = hypothesis(
        HypothesisKind.PATH_TRAVERSAL,
    )
    evidence = evidence_for(
        item,
        kind=EvidenceKind.ACTIVE_VALIDATION,
    )

    with pytest.raises(
        ValueError,
        match="active result",
    ):
        propose_validation(
            item,
            (evidence,),
        )


def test_proposal_skips_terminal_hypothesis() -> None:
    item = hypothesis(
        HypothesisKind.PATH_TRAVERSAL,
        status=HypothesisStatus.REJECTED,
    )
    evidence = evidence_for(item)

    assert (
        propose_validation(
            item,
            (evidence,),
        )
        is None
    )


def test_proposal_skips_unsupported_hypothesis() -> None:
    item = hypothesis(
        HypothesisKind.EXPOSED_DEBUG_METADATA,
    )
    evidence = evidence_for(item)

    assert (
        propose_validation(
            item,
            (evidence,),
        )
        is None
    )
