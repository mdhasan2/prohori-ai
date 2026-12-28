"""Unit tests for policy model invariants."""

import pytest
from pydantic import ValidationError

from prohori_ai.policy.models import (
    ApprovalRequirement,
    CapabilityClass,
    EmergencyStop,
    PolicyDecisionCode,
    ToolCapability,
)


def test_emergency_stop_defaults_to_disabled() -> None:
    stop = EmergencyStop()

    assert stop.enabled is False
    assert stop.reason is None


def test_disabled_emergency_stop_without_reason() -> None:
    stop = EmergencyStop(enabled=False)

    assert stop.enabled is False
    assert stop.reason is None


def test_enabled_emergency_stop_with_reason() -> None:
    stop = EmergencyStop(
        enabled=True,
        reason="Operator initiated stop",
    )

    assert stop.enabled is True
    assert stop.reason == "Operator initiated stop"


@pytest.mark.parametrize(
    "reason",
    [
        None,
        "",
        " ",
        "   ",
        "\t",
        "\n",
    ],
)
def test_enabled_emergency_stop_rejects_invalid_reason(
    reason: str | None,
) -> None:
    with pytest.raises(
        ValidationError,
        match="An enabled emergency stop requires a reason",
    ):
        EmergencyStop(
            enabled=True,
            reason=reason,
        )


def test_emergency_stop_is_immutable() -> None:
    stop = EmergencyStop(
        enabled=True,
        reason="Operator initiated stop",
    )

    with pytest.raises(ValidationError):
        stop.enabled = False


def test_emergency_stop_serialization_round_trip() -> None:
    stop = EmergencyStop(
        enabled=True,
        reason="Operator initiated stop",
    )

    restored = EmergencyStop.model_validate_json(stop.model_dump_json())

    assert restored == stop


@pytest.mark.parametrize(
    ("classification", "requirement"),
    [
        (
            CapabilityClass.PASSIVE,
            ApprovalRequirement.NONE,
        ),
        (
            CapabilityClass.ACTIVE,
            ApprovalRequirement.HUMAN,
        ),
        (
            CapabilityClass.DESTRUCTIVE,
            ApprovalRequirement.PERMANENT_DENY,
        ),
    ],
)
def test_capability_derives_approval_requirement(
    classification: CapabilityClass,
    requirement: ApprovalRequirement,
) -> None:
    capability = ToolCapability(
        name="test_capability",
        capability_class=classification,
    )

    assert capability.approval_requirement is requirement


def test_emergency_stop_decision_value_is_stable() -> None:
    assert PolicyDecisionCode.EMERGENCY_STOP_ACTIVE.value == "emergency_stop_active"


def test_emergency_stop_decision_value_round_trip() -> None:
    assert PolicyDecisionCode("emergency_stop_active") is PolicyDecisionCode.EMERGENCY_STOP_ACTIVE
