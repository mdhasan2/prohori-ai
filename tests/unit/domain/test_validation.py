"""Cross-model domain validation contracts."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from prohori_ai.domain.approval import ApprovalRecord
from prohori_ai.domain.audit import AuditEvent
from prohori_ai.domain.common import DomainModel
from prohori_ai.domain.evidence import (
    Evidence,
    EvidenceProvenance,
    EvidenceSourceType,
)
from prohori_ai.domain.finding import Finding, FindingStatus
from prohori_ai.domain.investigation import Investigation
from prohori_ai.domain.risk import RiskAssessment, RiskSeverity

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    "model_class",
    [
        Investigation,
        EvidenceProvenance,
        Evidence,
        RiskAssessment,
        Finding,
        ApprovalRecord,
        AuditEvent,
    ],
)
def test_domain_models_share_validation_configurartion(
    model_class: type[DomainModel],
) -> None:
    config = model_class.model_config

    assert config["extra"] == "forbid"
    assert config["frozen"] is True
    assert config["validate_default"] is True
    assert config["revalidate_instances"] == "always"
    assert config["allow_inf_nan"] is False
    assert config["hide_input_in_errors"] is True


def test_finding_rejects_invalid_existing_risk_instances() -> None:
    valid_risk = RiskAssessment.from_scores(
        likelihood=5,
        impact=5,
    )

    invalid_risk = valid_risk.model_copy(update={"severity": RiskSeverity.LOW})

    with pytest.raises(ValidationError):
        Finding(
            investigation_id=uuid4(),
            title="Local lab finding",
            description="Synthetic test finding",
            status=FindingStatus.CANDIDATE,
            risk=invalid_risk,
            created_at=NOW,
        )


def test_evidence_rejects_invalid_existing_provenance() -> None:
    provenance = EvidenceProvenance(
        source_type=EvidenceSourceType.TOOL,
        source_name="local-lab",
        captured_at=NOW,
        locator="lab-api:observation",
    )

    invalid_provenance = provenance.model_copy(update={"source_name": ""})

    with pytest.raises(ValidationError):
        Evidence(
            investigation_id=uuid4(),
            summary="Synthetic evidence",
            provenance=invalid_provenance,
            created_at=NOW,
        )


def test_confirmed_finding_copy_requires_revalidation() -> None:
    finding = Finding(
        investigation_id=uuid4(),
        title="Candidate finding",
        description="Synthetic test finding",
        created_at=NOW,
    )

    invalid = finding.model_copy(update={"status": FindingStatus.CONFIRMED})

    with pytest.raises(ValidationError):
        Finding.model_validate(invalid)


def test_constructed_approval_requires_revalidation() -> None:
    invalid = ApprovalRecord.model_construct(
        approval_id="approval-001",
        investigation_id="investigation-001",
        action="validate",
        decision="approved",
        approver="human-001",
        scope="lab-api",
        created_at=NOW,
        expires_at=NOW - timedelta(minutes=1),
    )

    with pytest.raises(ValidationError):
        ApprovalRecord.model_validate(invalid)
