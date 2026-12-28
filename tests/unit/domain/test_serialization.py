"""Serialization contracts for all primary domain models."""

import json
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from uuid import UUID

import pytest
from pydantic import ValidationError

from prohori_ai.domain.approval import ApprovalRecord
from prohori_ai.domain.audit import AuditAction, AuditEvent
from prohori_ai.domain.common import DomainModel
from prohori_ai.domain.evidence import (
    Evidence,
    EvidenceProvenance,
    EvidenceSourceType,
)
from prohori_ai.domain.finding import Finding, FindingStatus
from prohori_ai.domain.investigation import (
    Investigation,
    InvestigationState,
)
from prohori_ai.domain.risk import RiskAssessment, RiskSeverity
from prohori_ai.domain.serialization import (
    deserialize_domain,
    round_trip_domain,
    serialize_domain,
)

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)

INVESTIGATION_ID = UUID("00000000-0000-4000-8000-000000000001")

EVIDENCE_ID = UUID("00000000-0000-4000-8000-000000000002")

FINDING_ID = UUID("00000000-0000-4000-8000-000000000003")


@pytest.fixture
def investigation() -> Investigation:
    return Investigation(
        id=INVESTIGATION_ID,
        name="Local lab assessment",
        objective="Verify domain serialization",
        state=InvestigationState.SCOPED,
        created_at=NOW,
    )


@pytest.fixture
def provenance() -> EvidenceProvenance:
    return EvidenceProvenance(
        source_type=EvidenceSourceType.TOOL,
        source_name="local-lab",
        source_version="1.0.0",
        captured_at=NOW,
        locator="lab-api:observation",
    )


@pytest.fixture
def evidence(provenance: EvidenceProvenance) -> Evidence:
    return Evidence(
        id=EVIDENCE_ID,
        investigation_id=INVESTIGATION_ID,
        summary="Synthetic evidence",
        provenance=provenance,
        sha256="a" * 64,
        created_at=NOW,
    )


@pytest.fixture
def risk() -> RiskAssessment:
    return RiskAssessment.from_scores(
        likelihood=3,
        impact=4,
    )


@pytest.fixture
def finding(risk: RiskAssessment) -> Finding:
    return Finding(
        id=FINDING_ID,
        investigation_id=INVESTIGATION_ID,
        title="Confirmed local lab finding",
        description="Synthetic test finding",
        status=FindingStatus.CONFIRMED,
        evidence_ids=(EVIDENCE_ID,),
        risk=risk,
        created_at=NOW,
    )


@pytest.fixture
def approval() -> ApprovalRecord:
    return ApprovalRecord(
        approval_id="approval-001",
        investigation_id=str(INVESTIGATION_ID),
        action="validate",
        decision="approved",
        approver="human-001",
        scope="lab-api",
        reason="Authorized test",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )


@pytest.fixture
def audit_event() -> AuditEvent:
    return AuditEvent(
        investigation_id=str(INVESTIGATION_ID),
        actor="human:human-001",
        action=AuditAction.APPROVAL_GRANTED,
        subject="approval:approval-001",
        correlation_id="corr-001",
        created_at=NOW,
        details={
            "decision": "approved",
            "attempts": 1,
            "confidence": 0.95,
            "success": True,
            "error": None,
        },
    )


@pytest.fixture
def domain_records(
    investigation: Investigation,
    provenance: EvidenceProvenance,
    evidence: Evidence,
    risk: RiskAssessment,
    finding: Finding,
    approval: ApprovalRecord,
    audit_event: AuditEvent,
) -> tuple[DomainModel, ...]:
    return (
        investigation,
        provenance,
        evidence,
        risk,
        finding,
        approval,
        audit_event,
    )


def test_all_domain_models_round_trip(
    domain_records: tuple[DomainModel, ...],
) -> None:
    for record in domain_records:
        restored = round_trip_domain(record)

        assert type(restored) is type(record)
        assert restored == record


def test_all_models_produce_json_objects(
    domain_records: tuple[DomainModel, ...],
) -> None:
    for record in domain_records:
        payload = serialize_domain(record)

        assert isinstance(json.loads(payload), dict)


def test_investigation_identity_is_preserved(
    investigation: Investigation,
) -> None:
    restored = round_trip_domain(investigation)

    assert restored.id == INVESTIGATION_ID
    assert restored.created_at == NOW
    assert restored.created_at.tzinfo is UTC
    assert restored.state is InvestigationState.SCOPED


def test_evidence_provenance_is_preserved(
    evidence: Evidence,
) -> None:
    restored = round_trip_domain(evidence)

    assert restored.id == EVIDENCE_ID
    assert restored.investigation_id == INVESTIGATION_ID
    assert restored.provenance == evidence.provenance
    assert restored.provenance.source_type is EvidenceSourceType.TOOL
    assert restored.sha256 == evidence.sha256


def test_finding_nested_risk_is_preserved(
    finding: Finding,
) -> None:
    restored = round_trip_domain(finding)

    assert restored.id == FINDING_ID
    assert restored.status is FindingStatus.CONFIRMED
    assert restored.evidence_ids == (EVIDENCE_ID,)
    assert isinstance(restored.evidence_ids, tuple)

    assert restored.risk is not None
    assert restored.risk.score == 12
    assert restored.risk.severity is RiskSeverity.HIGH


def test_approval_validity_window_is_preserved(
    approval: ApprovalRecord,
) -> None:
    restored = round_trip_domain(approval)

    assert restored.approval_id == approval.approval_id
    assert restored.created_at == approval.created_at
    assert restored.expires_at == approval.expires_at

    assert restored.is_valid_at(NOW)
    assert not restored.is_valid_at(restored.expires_at)


def test_audit_metadata_remains_immutable(
    audit_event: AuditEvent,
) -> None:
    restored = round_trip_domain(audit_event)

    assert restored.event_id == audit_event.event_id

    assert restored.correlation_id == audit_event.correlation_id

    assert isinstance(restored.details, MappingProxyType)

    assert type(restored.details["attempts"]) is int
    assert type(restored.details["confidence"]) is float
    assert restored.details["success"] is True
    assert restored.details["error"] is None


def test_serialized_audit_metadata_is_json_compatible(
    audit_event: AuditEvent,
) -> None:
    payload = json.loads(serialize_domain(audit_event))

    assert isinstance(payload["details"], dict)
    assert payload["details"]["decision"] == "approved"


def test_serialization_accepts_utf8_bytes(
    investigation: Investigation,
) -> None:
    payload = serialize_domain(investigation).encode("utf-8")

    restored = deserialize_domain(
        Investigation,
        payload,
    )

    assert restored == investigation


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "{",
        "not-json",
        "null",
        "[]",
    ],
)
def test_invalid_json_is_rejected(payload: str) -> None:
    with pytest.raises(ValidationError):
        deserialize_domain(Investigation, payload)


def test_unknown_serialized_field_is_rejected(
    investigation: Investigation,
) -> None:
    payload = json.loads(serialize_domain(investigation))

    payload["unexpected_field"] = True

    with pytest.raises(
        ValidationError,
        match="extra_forbidden",
    ):
        deserialize_domain(
            Investigation,
            json.dumps(payload),
        )


def test_invalid_serialized_risk_is_rejected(
    risk: RiskAssessment,
) -> None:
    payload = json.loads(serialize_domain(risk))
    payload["severity"] = "low"

    with pytest.raises(
        ValidationError,
        match="severity must be",
    ):
        deserialize_domain(
            RiskAssessment,
            json.dumps(payload),
        )


def test_serialization_rejects_invalid_existing_model(
    risk: RiskAssessment,
) -> None:
    invalid = risk.model_copy(update={"severity": RiskSeverity.LOW})

    with pytest.raises(ValidationError):
        serialize_domain(invalid)


def test_wrong_domain_type_is_rejected(
    finding: Finding,
) -> None:
    with pytest.raises(ValidationError):
        deserialize_domain(
            Investigation,
            serialize_domain(finding),
        )


def test_round_trip_preserves_serialized_representation(
    domain_records: tuple[DomainModel, ...],
) -> None:
    for record in domain_records:
        original = serialize_domain(record)

        restored = round_trip_domain(record)

        assert json.loads(serialize_domain(restored)) == json.loads(original)
