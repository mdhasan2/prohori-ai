"""Tests for human approval records."""

from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from prohori_ai.domain.approval import ApprovalRecord

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)

APPROVAL_ID = "approval-001"
INVESTIGATION_ID = "investigation-001"


@pytest.fixture
def valid_approval() -> ApprovalRecord:
    """Create a deterministic human approval record."""
    return ApprovalRecord(
        approval_id=APPROVAL_ID,
        investigation_id=INVESTIGATION_ID,
        action="validate_path_traversal",
        decision="approved",
        approver="human-001",
        scope="lab-api",
        reason="Authorized local lab assessment",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )


def test_create_approval(
    valid_approval: ApprovalRecord,
) -> None:
    assert valid_approval.approval_id == APPROVAL_ID
    assert valid_approval.investigation_id == INVESTIGATION_ID
    assert valid_approval.decision == "approved"
    assert valid_approval.scope == "lab-api"
    assert valid_approval.approver == "human-001"
    assert valid_approval.created_at == NOW
    assert valid_approval.is_approved


def test_generated_approval_identifier(
    valid_approval: ApprovalRecord,
) -> None:
    payload = valid_approval.model_dump()
    payload.pop("approval_id")

    record = ApprovalRecord.model_validate(payload)

    assert UUID(record.approval_id).version == 4


def test_approval_identifier_is_unique(
    valid_approval: ApprovalRecord,
) -> None:
    payload = valid_approval.model_dump()
    payload.pop("approval_id")

    first = ApprovalRecord.model_validate(payload)
    second = ApprovalRecord.model_validate(payload)

    assert first.approval_id != second.approval_id


@pytest.mark.parametrize(
    "field",
    [
        "approval_id",
        "investigation_id",
        "action",
        "approver",
        "scope",
        "reason",
    ],
)
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_approval_fields_are_rejected(
    valid_approval: ApprovalRecord,
    field: str,
    value: str,
) -> None:
    payload = valid_approval.model_dump()
    payload[field] = value

    with pytest.raises(ValidationError):
        ApprovalRecord.model_validate(payload)


@pytest.mark.parametrize("field", ["action", "scope"])
@pytest.mark.parametrize("value", [" lab-api", "lab-api "])
def test_ambiguous_binding_is_rejected(
    valid_approval: ApprovalRecord,
    field: str,
    value: str,
) -> None:
    payload = valid_approval.model_dump()
    payload[field] = value

    with pytest.raises(
        ValidationError,
        match="surrounding whitespace",
    ):
        ApprovalRecord.model_validate(payload)


@pytest.mark.parametrize("field", ["action", "scope"])
def test_non_string_binding_is_rejected(
    valid_approval: ApprovalRecord,
    field: str,
) -> None:
    payload = valid_approval.model_dump()
    payload[field] = 123

    with pytest.raises(
        ValidationError,
        match="must be strings",
    ):
        ApprovalRecord.model_validate(payload)


@pytest.mark.parametrize(
    "decision",
    ["pending", "unknown", "denied", True, None],
)
def test_invalid_decision_is_rejected(
    valid_approval: ApprovalRecord,
    decision: object,
) -> None:
    payload = valid_approval.model_dump()
    payload["decision"] = decision

    with pytest.raises(ValidationError):
        ApprovalRecord.model_validate(payload)


@pytest.mark.parametrize(
    "field",
    ["created_at", "expires_at"],
)
def test_naive_timestamp_is_rejected(
    valid_approval: ApprovalRecord,
    field: str,
) -> None:
    payload = valid_approval.model_dump()
    payload[field] = datetime(2026, 1, 1, 12)

    with pytest.raises(
        ValidationError,
        match="timezone-aware",
    ):
        ApprovalRecord.model_validate(payload)


def test_expiration_is_normalized_to_utc(
    valid_approval: ApprovalRecord,
) -> None:
    payload = valid_approval.model_dump()

    eastern = timezone(timedelta(hours=-5))

    payload["expires_at"] = datetime(
        2026,
        1,
        1,
        7,
        15,
        tzinfo=eastern,
    )

    record = ApprovalRecord.model_validate(payload)

    assert record.expires_at == NOW + timedelta(minutes=15)
    assert record.expires_at.tzinfo is UTC


@pytest.mark.parametrize(
    "offset",
    [
        timedelta(minutes=-1),
        timedelta(0),
    ],
)
def test_expiration_must_follow_creation(
    valid_approval: ApprovalRecord,
    offset: timedelta,
) -> None:
    payload = valid_approval.model_dump()
    payload["expires_at"] = NOW + offset

    with pytest.raises(
        ValidationError,
        match="expires_at must be later",
    ):
        ApprovalRecord.model_validate(payload)


def test_missing_expiration_is_rejected(
    valid_approval: ApprovalRecord,
) -> None:
    payload = valid_approval.model_dump()
    payload.pop("expires_at")

    with pytest.raises(ValidationError):
        ApprovalRecord.model_validate(payload)


def test_approval_is_valid_at_creation(
    valid_approval: ApprovalRecord,
) -> None:
    assert valid_approval.is_valid_at(NOW)


def test_approval_is_valid_before_expiration(
    valid_approval: ApprovalRecord,
) -> None:
    assert valid_approval.is_valid_at(NOW + timedelta(minutes=14))


def test_approval_is_invalid_before_creation(valid_approval: ApprovalRecord) -> None:
    assert not valid_approval.is_valid_at(NOW - timedelta(seconds=1))


def test_approval_expires_at_exact_boundary(
    valid_approval: ApprovalRecord,
) -> None:
    expiration = valid_approval.expires_at

    assert valid_approval.is_expired(expiration)
    assert not valid_approval.is_valid_at(expiration)


def test_approval_is_not_expired_before_boundary(
    valid_approval: ApprovalRecord,
) -> None:
    assert not valid_approval.is_expired(NOW)


def test_approval_is_invalid_after_expiration(
    valid_approval: ApprovalRecord,
) -> None:
    assert not valid_approval.is_valid_at(NOW + timedelta(minutes=16))


def test_rejected_approval_is_never_valid(
    valid_approval: ApprovalRecord,
) -> None:
    payload = valid_approval.model_dump()
    payload["decision"] = "rejected"

    record = ApprovalRecord.model_validate(payload)

    assert not record.is_approved
    assert not record.is_valid_at(NOW)


def test_matching_approval(
    valid_approval: ApprovalRecord,
) -> None:
    assert valid_approval.matches(
        investigation_id=INVESTIGATION_ID,
        action="validate_path_traversal",
        scope="lab-api",
        at=NOW,
    )


@pytest.mark.parametrize(
    ("investigation_id", "action", "scope"),
    [
        (
            "different-investigation",
            "validate_path_traversal",
            "lab-api",
        ),
        (
            INVESTIGATION_ID,
            "different-action",
            "lab-api",
        ),
        (
            INVESTIGATION_ID,
            "validate_path_traversal",
            "different-asset",
        ),
        (
            INVESTIGATION_ID,
            "validate_path_traversal",
            "lab-api ",
        ),
    ],
)
def test_approval_binding_mismatch(
    valid_approval: ApprovalRecord,
    investigation_id: str,
    action: str,
    scope: str,
) -> None:
    assert not valid_approval.matches(
        investigation_id=investigation_id,
        action=action,
        scope=scope,
        at=NOW,
    )


def test_expired_approval_does_not_match(
    valid_approval: ApprovalRecord,
) -> None:
    assert not valid_approval.matches(
        investigation_id=INVESTIGATION_ID,
        action="validate_path_traversal",
        scope="lab-api",
        at=valid_approval.expires_at,
    )


def test_unbound_approval_does_not_match(
    valid_approval: ApprovalRecord,
) -> None:
    payload = valid_approval.model_dump()
    payload["investigation_id"] = None

    record = ApprovalRecord.model_validate(payload)

    assert not record.matches(
        investigation_id=INVESTIGATION_ID,
        action="validate_path_traversal",
        scope="lab-api",
        at=NOW,
    )


def test_validity_check_rejects_naive_time(
    valid_approval: ApprovalRecord,
) -> None:
    with pytest.raises(
        ValueError,
        match="timezone-aware",
    ):
        valid_approval.is_valid_at(datetime(2026, 1, 1, 12))


def test_apporval_is_immutable(
    valid_approval: ApprovalRecord,
) -> None:
    with pytest.raises(
        ValidationError,
        match="frozen",
    ):
        valid_approval.decision = "rejected"


def test_extra_approval_fields_are_rejected(
    valid_approval: ApprovalRecord,
) -> None:
    payload = valid_approval.model_dump()
    payload["unexpected_field"] = True

    with pytest.raises(
        ValidationError,
        match="extra_forbidden",
    ):
        ApprovalRecord.model_validate(payload)


def test_approval_serialization_round_trip(
    valid_approval: ApprovalRecord,
) -> None:
    restored = ApprovalRecord.model_validate_json(valid_approval.model_dump_json())

    assert restored == valid_approval
    assert restored.is_valid_at(NOW)


def test_legacy_approval_fields_remain_supported() -> None:
    record = ApprovalRecord(
        approval_id="approval-legacy",
        action="validate_path_traversal",
        decision="approved",
        approver="human-001",
        scope="lab-api",
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    assert record.approval_id == "approval-legacy"
    assert record.investigation_id is None
    assert record.reason is None


@pytest.mark.parametrize(
    "field",
    ["approval_id", "approved", "investigation_id"],
)
@pytest.mark.parametrize(
    "value",
    [
        " identity",
        "identity ",
        "identity\n",
        "identity\x00",
    ],
)
def test_approval_identity_rejects_ambiguous_values(
    valid_approval: ApprovalRecord,
    field: str,
    value: str,
) -> None:
    payload = valid_approval.model_dump()
    payload[field] = value

    with pytest.raises(ValidationError):
        ApprovalRecord.model_validate(payload)


def test_invalid_approval_copy_is_rejected(
    valid_approval: ApprovalRecord,
) -> None:
    invalid = valid_approval.model_copy(update={"expires_at": valid_approval.created_at})

    with pytest.raises(
        ValidationError,
        match="expires_at must be later",
    ):
        ApprovalRecord.model_validate(invalid)
