"""Tests for the AuditEvent domain model."""

from datetime import UTC, datetime, timedelta, timezone
from types import MappingProxyType
from uuid import UUID

import pytest
from pydantic import ValidationError

from prohori_ai.domain.audit import (
    AuditAction,
    AuditEvent,
    normalize_metadata_key,
)

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)

INVESTIGATION_ID = "inv-001"
CORRELATION_ID = "corr-001"


@pytest.fixture
def audit_event() -> AuditEvent:
    """Create a valid structured audit event."""
    return AuditEvent(
        investigation_id=INVESTIGATION_ID,
        actor="human:human-001",
        action=AuditAction.VALIDATION_APPROVED,
        subject="validation_proposal:proposal-001",
        correlation_id=CORRELATION_ID,
        created_at=NOW,
        details={
            "investigation_id": INVESTIGATION_ID,
            "asset_id": "lab-api",
            "capability": "validate_path_traversal",
            "decision": "approved",
        },
    )


def test_create_audit_event(
    audit_event: AuditEvent,
) -> None:
    assert isinstance(audit_event.event_id, UUID)
    assert audit_event.event_id.version == 4

    assert audit_event.investigation_id == INVESTIGATION_ID

    assert audit_event.actor == "human:human-001"

    assert audit_event.action == "validation.approved"

    assert audit_event.subject == "validation_proposal:proposal-001"

    assert audit_event.correlation_id == CORRELATION_ID

    assert audit_event.created_at == NOW

    assert audit_event.details["asset_id"] == "lab-api"

    assert audit_event.details["decision"] == "approved"


def test_audit_event_identifiers_are_unique(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()
    payload.pop("event_id")

    first = AuditEvent.model_validate(payload)
    second = AuditEvent.model_validate(payload)

    assert first.event_id != second.event_id


def test_actor_identity_is_structured(
    audit_event: AuditEvent,
) -> None:
    assert audit_event.actor_type == "human"
    assert audit_event.actor_id == "human-001"


def test_subject_identity_is_structured(
    audit_event: AuditEvent,
) -> None:
    assert audit_event.subject_type == "validation_proposal"
    assert audit_event.subject_id == "proposal-001"


@pytest.mark.parametrize(
    "field",
    [
        "actor",
        "action",
        "subject",
        "correlation_id",
        "investigation_id",
    ],
)
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_audit_fields_are_rejected(
    audit_event: AuditEvent,
    field: str,
    value: str,
) -> None:
    payload = audit_event.model_dump()
    payload[field] = value

    with pytest.raises(ValidationError):
        AuditEvent.model_validate(payload)


@pytest.mark.parametrize(
    "field",
    ["actor", "subject"],
)
@pytest.mark.parametrize(
    "value",
    [
        "invalid-identity",
        ":identifier",
        "type:",
        "type:   ",
        "type :identifier",
        "type: identifier",
    ],
)
def test_invalid_structured_identity(
    audit_event: AuditEvent,
    field: str,
    value: str,
) -> None:
    payload = audit_event.model_dump()
    payload[field] = value

    with pytest.raises(ValidationError):
        AuditEvent.model_validate(payload)


def test_naive_event_timestamp_is_rejected(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()

    payload["created_at"] = datetime(
        2026,
        1,
        1,
        12,
    )

    with pytest.raises(
        ValidationError,
        match="timezone-aware",
    ):
        AuditEvent.model_validate(payload)


def test_event_timestamp_is_normalized_to_utc(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()

    payload["created_at"] = datetime(
        2026,
        1,
        1,
        7,
        tzinfo=timezone(timedelta(hours=-5)),
    )

    restored = AuditEvent.model_validate(payload)

    assert restored.created_at == NOW
    assert restored.created_at.tzinfo is UTC


def test_audit_event_is_frozen(
    audit_event: AuditEvent,
) -> None:
    with pytest.raises(ValidationError, match="frozen"):
        audit_event.action = "validation.rejcted"


def test_audit_details_use_immutable_mapping(
    audit_event: AuditEvent,
) -> None:
    assert isinstance(
        audit_event.details,
        MappingProxyType,
    )


def test_audit_metadata_cannot_be_modified(
    audit_event: AuditEvent,
) -> None:
    with pytest.raises(TypeError):
        audit_event.details["decision"] = "rejected"


def test_audit_metadata_copies_input_dictionary() -> None:
    metadata = {
        "decision": "approved",
    }

    event = AuditEvent(
        actor="human:human-001",
        action=AuditAction.APPROVAL_GRANTED,
        subject="approval:approval-001",
        correlation_id=CORRELATION_ID,
        details=metadata,
        created_at=NOW,
    )

    metadata["decision"] = "rejected"

    assert event.details["decision"] == "approved"


def test_supported_scalar_metadata(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()

    payload["details"] = {
        "asset_id": "lab-api",
        "attempts": 1,
        "confidence": 0.95,
        "approved": True,
        "error": None,
    }

    restored = AuditEvent.model_validate(payload)

    assert restored.details["asset_id"] == "lab-api"
    assert restored.details["attempts"] == 1
    assert type(restored.details["attempts"]) is int
    assert restored.details["confidence"] == 0.95
    assert restored.details["approved"] is True
    assert restored.details["error"] is None


@pytest.mark.parametrize(
    "value",
    [
        {"nested": "value"},
        ["first", "second"],
        object(),
        b"binary-data",
    ],
)
def test_non_scalar_metadata_is_rejected(
    audit_event: AuditEvent,
    value: object,
) -> None:
    payload = audit_event.model_dump()
    payload["details"] = {"metadata": value}

    with pytest.raises(ValidationError):
        AuditEvent.model_validate(payload)


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_non_finite_numbers_are_rejected(
    audit_event: AuditEvent,
    value: float,
) -> None:
    payload = audit_event.model_dump()
    payload["details"] = {"value": value}

    with pytest.raises(
        ValidationError,
        match="finite",
    ):
        AuditEvent.model_validate(payload)


@pytest.mark.parametrize(
    "key",
    [
        "password",
        "secret",
        "client_secret",
        "access_token",
        "refresh_token",
        "api-key",
        "private_key",
        "Authorization",
        "Cookie",
        "Set-Cookie",
        "API-KEY",
        " credentials ",
    ],
)
def test_sensitive_metadata_is_rejected(
    audit_event: AuditEvent,
    key: str,
) -> None:
    payload = audit_event.model_dump()
    payload["details"] = {key: "synthetic-test-value"}

    with pytest.raises(
        ValidationError,
        match="sensitive audit metadata",
    ):
        AuditEvent.model_validate(payload)


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("API-KEY", "api_key"),
        (" Authorization ", "authorization"),
        ("Set-Cookie", "set_cookie"),
        ("client secret", "client_secret"),
    ],
)
def test_normalize_metadata_key(
    key: str,
    expected: str,
) -> None:
    assert normalize_metadata_key(key) == expected


@pytest.mark.parametrize("key", ["", "   "])
def test_empty_metadata_keys_are_rejected(
    audit_event: AuditEvent,
    key: str,
) -> None:
    payload = audit_event.model_dump()
    payload["details"] = {key: "value"}

    with pytest.raises(
        ValidationError,
        match="keys must not be empty",
    ):
        AuditEvent.model_validate(payload)


def test_oversized_metadata_key_is_rejected(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()
    payload["details"] = {"a" * 201: "value"}

    with pytest.raises(
        ValidationError,
        match="200 characters",
    ):
        AuditEvent.model_validate(payload)


def test_oversized_metadata_value_is_rejected(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()
    payload["details"] = {"summary": "a" * 2_001}

    with pytest.raises(
        ValidationError,
        match="2000 characters",
    ):
        AuditEvent.model_validate(payload)


def test_conflicting_investigation_ids_are_rejected(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()

    payload["details"] = {
        "investigation_id": "different-investigation",
    }

    with pytest.raises(
        ValidationError,
        match="conflicts with audit metadata",
    ):
        AuditEvent.model_validate(payload)


@pytest.mark.parametrize(
    "value",
    ["", "   ", 123, True],
)
def test_invalid_metadata_investigation_id(
    audit_event: AuditEvent,
    value: object,
) -> None:
    payload = audit_event.model_dump()
    payload["details"] = {"investigation_id": value}

    with pytest.raises(
        ValidationError,
        match="non-empty string",
    ):
        AuditEvent.model_validate(payload)


def test_explicit_investigation_identity(
    audit_event: AuditEvent,
) -> None:
    assert audit_event.effective_investigation_id == INVESTIGATION_ID


def test_leagcy_metadata_investigation_identity(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()
    payload["investigation_id"] = None

    restored = AuditEvent.model_validate(payload)

    assert restored.effective_investigation_id == INVESTIGATION_ID


def test_system_event_may_have_no_investigation() -> None:
    event = AuditEvent(
        actor="system:supervisor",
        action=AuditAction.EMERGENCY_STOP,
        subject="system:runtime",
        correlation_id=CORRELATION_ID,
        created_at=NOW,
    )

    assert event.effective_investigation_id is None
    assert not event.details


def test_custom_action_remains_supported(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()
    payload["action"] = "custom.application_event"

    restored = AuditEvent.model_validate(payload)

    assert restored.action == "custom.application_event"


def test_extra_event_fields_are_rejected(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()
    payload["unexpected"] = True

    with pytest.raises(
        ValidationError,
        match="extra_forbidden",
    ):
        AuditEvent.model_validate(payload)


def test_details_serialize_to_dictionary(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()

    assert isinstance(payload["details"], dict)

    payload["details"]["decision"] = "rejected"

    assert audit_event.details["decision"] == "approved"


def test_audit_event_serialization_round_trip(
    audit_event: AuditEvent,
) -> None:
    restored = AuditEvent.model_validate_json(audit_event.model_dump_json())

    assert restored == audit_event

    assert isinstance(
        restored.details,
        MappingProxyType,
    )

    assert restored.event_id == audit_event.event_id

    assert restored.correlation_id == CORRELATION_ID


def test_multiple_events_share_correlation_id(
    audit_event: AuditEvent,
) -> None:
    second = AuditEvent(
        investigation_id=INVESTIGATION_ID,
        actor="system:supervisor",
        action=AuditAction.VALIDATION_COMPLETED,
        subject="validation_proposal:proposal-001",
        correlation_id=CORRELATION_ID,
        created_at=NOW + timedelta(seconds=1),
        details={
            "success": True,
        },
    )

    assert second.correlation_id == audit_event.correlation_id
    assert second.event_id != audit_event.event_id

    assert second.created_at > audit_event.created_at


def test_confirmed_finding_event_name_is_correct() -> None:
    assert AuditAction.FINDING_CONFIRMED.value == "finding.confirmed"


@pytest.mark.parametrize(
    "field",
    [
        "actor",
        "subject",
        "action",
        "correlation_id",
        "investigation_id",
    ],
)
@pytest.mark.parametrize("padding", ["leading", "trailing"])
def test_audit_identity_rejects_surrounding_whitespace(
    audit_event: AuditEvent,
    field: str,
    padding: str,
) -> None:
    payload = audit_event.model_dump()

    original = str(payload[field])

    if padding == "leading":
        payload[field] = f" {original}"
    else:
        payload[field] = f"{original} "

    with pytest.raises(ValidationError):
        AuditEvent.model_validate(payload)


def test_null_metadata_investigation_id_is_rejected(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()
    payload["details"] = {"investigation_id": None}

    with pytest.raises(ValidationError):
        AuditEvent.model_validate(payload)


def test_ambiguous_metadata_investigation_id_is_rejected(
    audit_event: AuditEvent,
) -> None:
    payload = audit_event.model_dump()

    payload["investigation_id"] = None
    payload["details"] = {
        "investigation_id": " inv-001",
    }

    with pytest.raises(ValidationError):
        AuditEvent.model_validate(payload)


def test_audit_revalidates_existing_instances(
    audit_event: AuditEvent,
) -> None:
    restored = AuditEvent.model_validate(audit_event)

    assert restored == audit_event
    assert isinstance(restored.details, MappingProxyType)
