from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256

import pytest

from prohori_ai.agents.red.findings import (
    build_structured_finding,
)
from prohori_ai.agents.red.models import (
    EvidenceKind,
    EvidenceRecord,
    FindingSeverity,
    HypothesisKind,
    RedFindingStatus,
    SecurityHypothesis,
    ValidationProposal,
    ValidationResult,
)
from prohori_ai.agents.red.proposals import (
    propose_validation,
)


def digest(value: str) -> str:
    return sha256(
        value.encode("utf-8"),
    ).hexdigest()


@dataclass(frozen=True)
class FindingCase:
    hypothesis: SecurityHypothesis
    passive: EvidenceRecord
    proposal: ValidationProposal
    active: EvidenceRecord
    binding: str
    result: ValidationResult


@pytest.fixture
def finding_case() -> FindingCase:
    """Return a complete, internally consistent validation result."""

    hypothesis = SecurityHypothesis(
        hypothesis_id="hyp-path",
        asset_id="lab-api",
        kind=HypothesisKind.PATH_TRAVERSAL,
        rationale="Review bounded file access.",
    )

    passive_summary = "Public file access succeeded."

    passive = EvidenceRecord(
        evidence_id="passive-path",
        asset_id=hypothesis.asset_id,
        hypothesis_id=hypothesis.hypothesis_id,
        kind=EvidenceKind.PASSIVE_HTTP_CONTENT,
        source=("http://127.0.0.1:18080/files/readme.txt"),
        summary=passive_summary,
        collected_at=datetime(
            2026,
            12,
            17,
            12,
            0,
            tzinfo=UTC,
        ),
        collector="bounded_http_reader",
        content_sha256=digest(passive_summary),
    )

    proposal = propose_validation(
        hypothesis,
        (passive,),
    )

    assert proposal is not None

    active_summary = "Traversal proof returned bounded lab content."

    active = EvidenceRecord(
        evidence_id="active-path",
        asset_id=hypothesis.asset_id,
        hypothesis_id=hypothesis.hypothesis_id,
        kind=EvidenceKind.ACTIVE_VALIDATION,
        source="bounded_validation_executor",
        summary=active_summary,
        collected_at=datetime(
            2026,
            12,
            17,
            12,
            1,
            tzinfo=UTC,
        ),
        collector="bounded_validation_executor",
        content_sha256=digest(active_summary),
    )

    binding = digest("approved-scope")

    result = ValidationResult(
        proposal_id=proposal.proposal_id,
        asset_id=proposal.asset_id,
        hypothesis_id=proposal.hypothesis_id,
        binding=binding,
        confirmed=True,
        summary=active_summary,
        evidence=active,
        completed_at=active.collected_at,
    )

    return FindingCase(
        hypothesis=hypothesis,
        passive=passive,
        proposal=proposal,
        active=active,
        binding=binding,
        result=result,
    )


def test_confirmed_result_creates_bound_finding(
    finding_case: FindingCase,
) -> None:

    finding = build_structured_finding(
        hypothesis=finding_case.hypothesis,
        proposal=finding_case.proposal,
        passive_evidence=(finding_case.passive,),
        expected_binding=finding_case.binding,
        result=finding_case.result,
    )

    assert finding.status is RedFindingStatus.CONFIRMED
    assert finding.severity is FindingSeverity.HIGH
    assert finding.approval_binding == finding_case.binding
    assert finding.evidence_ids == (
        "passive-path",
        "active-path",
    )
    assert finding.evidence_digests == (
        finding_case.passive.content_sha256,
        finding_case.active.content_sha256,
    )
    assert finding.proposal_id == (finding_case.proposal.proposal_id)
    assert finding.asset_id == "lab-api"
    assert len(finding.finding_id) == 64


def test_finding_rejects_different_approval_binding(
    finding_case: FindingCase,
) -> None:
    """Approval for one scope cannot authorize another scope."""
    with pytest.raises(
        ValueError,
        match="different approval binding",
    ):
        build_structured_finding(
            hypothesis=finding_case.hypothesis,
            proposal=finding_case.proposal,
            passive_evidence=(finding_case.passive,),
            expected_binding=digest(
                "different-scope",
            ),
            result=finding_case.result,
        )


def test_not_confirmed_result_is_informational(
    finding_case: FindingCase,
) -> None:
    """A negative validation remains recorded without claiming risk."""

    not_confirmed_result = finding_case.result.model_copy(
        update={
            "confirmed": False,
            "summary": ("The bounded validation did not reproduce path traversal."),
        }
    )

    finding = build_structured_finding(
        hypothesis=finding_case.hypothesis,
        proposal=finding_case.proposal,
        passive_evidence=(finding_case.passive,),
        expected_binding=finding_case.binding,
        result=not_confirmed_result,
    )

    assert finding.status is RedFindingStatus.NOT_CONFIRMED
    assert finding.severity is FindingSeverity.INFORMATIONAL
    assert finding.summary == ("The bounded validation did not reproduce path traversal.")
    assert finding.approval_binding == (finding_case.binding)


def test_finding_rejects_changed_passive_evidence(
    finding_case: FindingCase,
) -> None:
    """Evidence changed after proposal creation must fail closed."""

    changed_summary = "Public file access returned different content."

    changed_passive = finding_case.passive.model_copy(
        update={
            "summary": changed_summary,
            "content_sha256": digest(
                changed_summary,
            ),
        }
    )

    with pytest.raises(
        ValueError,
        match=("Proposal no longer matches passive evidence"),
    ):
        build_structured_finding(
            hypothesis=finding_case.hypothesis,
            proposal=finding_case.proposal,
            passive_evidence=(changed_passive,),
            expected_binding=finding_case.binding,
            result=finding_case.result,
        )


def test_finding_rejects_active_evidence_missing_digest(
    finding_case: FindingCase,
) -> None:
    """Active validation evidence must be content-addressed."""

    active_without_digest = finding_case.active.model_copy(
        update={
            "content_sha256": None,
        }
    )

    result_without_digest = finding_case.result.model_copy(
        update={
            "evidence": active_without_digest,
        }
    )

    with pytest.raises(
        ValueError,
        match=("Validation evidence content digest is missing"),
    ):
        build_structured_finding(
            hypothesis=finding_case.hypothesis,
            proposal=finding_case.proposal,
            passive_evidence=(finding_case.passive,),
            expected_binding=finding_case.binding,
            result=result_without_digest,
        )


def test_finding_rejects_active_evidence_from_another_asset(
    finding_case: FindingCase,
) -> None:
    """Executor evidence cannot be substituted across assets."""

    wrong_asset_evidence = finding_case.active.model_copy(
        update={
            "asset_id": "other-api",
        }
    )

    wrong_asset_result = finding_case.result.model_copy(
        update={
            "evidence": wrong_asset_evidence,
        }
    )

    with pytest.raises(
        ValueError,
        match=("Validation evidence does not match the proposal"),
    ):
        build_structured_finding(
            hypothesis=finding_case.hypothesis,
            proposal=finding_case.proposal,
            passive_evidence=(finding_case.passive,),
            expected_binding=finding_case.binding,
            result=wrong_asset_result,
        )
