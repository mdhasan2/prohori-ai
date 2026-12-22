"""Tests for the Finding domain model."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from prohori_ai.domain.finding import (
    Finding,
    FindingStatus,
)
from prohori_ai.domain.risk import (
    RiskAssessment,
    RiskSeverity,
)

NOW = datetime.now(UTC)

FINDING_ID = UUID("00000000-0000-0000-0000-000000000001")

INVESTIGATION_ID = UUID("00000000-0000-0000-0000-000000000002")


@pytest.fixture
def finding() -> Finding:
    """Create a valid unconfiremd finding."""
    return Finding(
        id=FINDING_ID,
        investigation_id=INVESTIGATION_ID,
        title="Potential Path Traversal",
        description=("A file endpoint may allow directory traversal."),
        status=FindingStatus.CANDIDATE,
        evidence_ids=(),
        risk=RiskAssessment.from_scores(
            likelihood=3,
            impact=4,
        ),
        created_at=NOW,
    )


def test_create_finding(
    finding: Finding,
) -> None:
    assert finding.id == FINDING_ID
    assert finding.investigation_id == INVESTIGATION_ID
    assert finding.status is FindingStatus.CANDIDATE
    assert finding.risk is not None
    assert finding.risk.score == 12
    assert finding.risk.severity is RiskSeverity.HIGH
    assert finding.evidence_ids == ()


@pytest.mark.parametrize(
    "status",
    [
        FindingStatus.CONFIRMED,
        FindingStatus.ACCEPTED_RISK,
        FindingStatus.REMEDIATED,
    ],
)
def test_established_findings_require_evidence(
    finding: Finding,
    status: FindingStatus,
) -> None:
    payload = finding.model_dump()
    payload["status"] = status
    payload["evidence_ids"] = ()

    with pytest.raises(
        ValidationError,
        match="require supporting evidence",
    ):
        Finding.model_validate(payload)


@pytest.mark.parametrize(
    "status",
    [
        FindingStatus.CONFIRMED,
        FindingStatus.ACCEPTED_RISK,
        FindingStatus.REMEDIATED,
    ],
)
def test_established_findings_accept_evidence(
    finding: Finding,
    status: FindingStatus,
) -> None:
    evidence_id = uuid4()

    payload = finding.model_dump()
    payload["status"] = status
    payload["evidence_ids"] = (evidence_id,)

    restored = Finding.model_validate(payload)

    assert restored.status is status
    assert restored.evidence_ids == (evidence_id,)


@pytest.mark.parametrize(
    "status",
    [
        FindingStatus.CANDIDATE,
        FindingStatus.REJECTED,
    ],
)
def test_unconfirmed_findings_may_omit_evidence(
    finding: Finding,
    status: FindingStatus,
) -> None:
    payload = finding.model_dump()
    payload["status"] = status
    payload["evidence_ids"] = ()

    restored = Finding.model_validate(payload)

    assert restored.status is status
    assert restored.evidence_ids == ()


def test_duplicate_evidence_ids_are_rejected(
    finding: Finding,
) -> None:
    evidence_id = uuid4()

    payload = finding.model_dump()
    payload["evidence_ids"] = (
        evidence_id,
        evidence_id,
    )

    with pytest.raises(
        ValidationError,
        match="unique identifiers",
    ):
        Finding.model_validate(payload)


def test_multiple_unique_evidence_ids_are_accepted(
    finding: Finding,
) -> None:
    evidence_ids = (uuid4(), uuid4())

    payload = finding.model_dump()
    payload["status"] = FindingStatus.CONFIRMED
    payload["evidence_ids"] = evidence_ids

    restored = Finding.model_validate(payload)

    assert restored.evidence_ids == evidence_ids


def test_finding_rejects_invalid_nested_risk(
    finding: Finding,
) -> None:
    payload = finding.model_dump()

    payload["risk"] = {"likelihood": 5, "impact": 5, "severity": RiskSeverity.LOW}

    with pytest.raises(
        ValidationError,
        match="severity must be",
    ):
        Finding.model_validate(payload)


def test_candidate_finding_can_omit_risk(
    finding: Finding,
) -> None:
    payload = finding.model_dump()
    payload["risk"] = None

    restored = Finding.model_validate(payload)

    assert restored.risk is None


@pytest.mark.parametrize(
    "field",
    ["title", "description"],
)
def test_empty_finding_fields_are_rejected(
    finding: Finding,
    field: str,
) -> None:
    payload = finding.model_dump()
    payload[field] = "   "

    with pytest.raises(ValidationError):
        Finding.model_validate(payload)


def test_finding_is_frozen(
    finding: Finding,
) -> None:
    with pytest.raises(
        ValidationError,
        match="frozen",
    ):
        finding.status = FindingStatus.CONFIRMED


def test_finding_serialization_round_trip(
    finding: Finding,
) -> None:
    restored = Finding.model_validate_json(finding.model_dump_json())

    assert restored == finding
    assert restored.risk == finding.risk


def test_confiremed_finding_serialization_round_trip(
    finding: Finding,
) -> None:
    payload = finding.model_dump()
    payload["status"] = FindingStatus.CONFIRMED
    payload["evidence_ids"] = (uuid4(),)

    original = Finding.model_validate(payload)

    restored = Finding.model_validate_json(original.model_dump_json())

    assert restored == original
