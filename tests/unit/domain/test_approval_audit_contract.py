"""Tests for related approval and audit domain contracts."""

from datetime import UTC, datetime, timedelta

from prohori_ai.domain.approval import ApprovalRecord
from prohori_ai.domain.audit import AuditAction, AuditEvent

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


def test_approval_can_be_referenced_by_audit_event() -> None:
    approval = ApprovalRecord(
        approval_id="approval-001",
        investigation_id="investigation-001",
        action="validate_path_traversal",
        decision="approved",
        approver="human-001",
        scope="lab-api",
        reason="Authorized local lab",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )

    event = AuditEvent(
        investigation_id=approval.investigation_id,
        actor=f"human:{approval.approver}",
        action=AuditAction.APPROVAL_GRANTED,
        subject=f"approval:{approval.approval_id}",
        correlation_id="corr-001",
        created_at=NOW,
        details={
            "approval_id": approval.approval_id,
            "decision": approval.decision,
            "scope": approval.scope,
            "approved_action": approval.action,
        },
    )

    assert event.actor_id == approval.approver

    assert event.subject_id == approval.approval_id

    assert event.investigation_id == approval.investigation_id

    assert event.details["decision"] == approval.decision

    assert event.details["scope"] == approval.scope

    assert event.action == AuditAction.APPROVAL_GRANTED


def test_rejected_approval_can_be_recorded() -> None:
    approval = ApprovalRecord(
        approval_id="approval-002",
        investigation_id="investigation-001",
        action="validate_path_traversal",
        decision="rejected",
        approver="human-001",
        scope="lab-api",
        reason="Insufficient justification",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )

    event = AuditEvent(
        investigation_id=approval.investigation_id,
        actor=f"human:{approval.approver}",
        action=AuditAction.APPROVAL_REJECTED,
        subject=f"approval:{approval.approval_id}",
        correlation_id="corr-002",
        created_at=NOW,
        details={
            "decision": approval.decision,
        },
    )

    assert not approval.is_valid_at(NOW)

    assert event.action == AuditAction.APPROVAL_REJECTED

    assert event.details["decision"] == "rejected"


def test_expired_approval_can_be_audited() -> None:
    approval = ApprovalRecord(
        approval_id="approval-003",
        investigation_id="investigation-001",
        action="validate_path_traversal",
        decision="approved",
        approver="human-001",
        scope="lab-api",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )

    current_time = NOW + timedelta(minutes=16)

    assert approval.is_expired(current_time)

    assert not approval.is_valid_at(current_time)

    event = AuditEvent(
        investigation_id=approval.investigation_id,
        actor="system:supervisor",
        action=AuditAction.ACTION_BLOCKED,
        subject=f"approval:{approval.approval_id}",
        correlation_id="corr-003",
        created_at=current_time,
        details={
            "reason": "approval_expired",
            "approval_id": approval.approval_id,
        },
    )

    assert event.action == AuditAction.ACTION_BLOCKED

    assert event.details["reason"] == "approval_expired"
