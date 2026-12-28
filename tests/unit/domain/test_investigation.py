"""Tests for the Investigation domain model."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from prohori_ai.domain.investigation import (
    ALLOWED_TRANSITIONS,
    InvalidInvestigationTransitionError,
    Investigation,
    InvestigationState,
)


@pytest.fixture
def investigation() -> Investigation:
    """Create a valid new investigation"""
    return Investigation(
        name="Local Lab Security Assessment",
        objective="Assess an authorized local lab",
        state=InvestigationState.CREATED,
        created_at=datetime.now(UTC),
    )


def test_create_investigation(
    investigation: Investigation,
) -> None:
    assert investigation.id is not None
    assert investigation.id.version == 4
    assert investigation.name == "Local Lab Security Assessment"
    assert investigation.objective == "Assess an authorized local lab"
    assert investigation.state is InvestigationState.CREATED
    assert investigation.created_at.tzinfo is UTC
    assert not investigation.is_terminal


def test_all_states_have_transition_rules() -> None:
    assert set(ALLOWED_TRANSITIONS) == set(InvestigationState)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (
            InvestigationState.CREATED,
            InvestigationState.SCOPED,
        ),
        (
            InvestigationState.SCOPED,
            InvestigationState.DISCOVERING,
        ),
        (
            InvestigationState.DISCOVERING,
            InvestigationState.AWAITING_APPROVAL,
        ),
        (
            InvestigationState.AWAITING_APPROVAL,
            InvestigationState.VALIDATING,
        ),
        (
            InvestigationState.VALIDATING,
            InvestigationState.ANALYZING,
        ),
        (
            InvestigationState.ANALYZING,
            InvestigationState.COMPLETED,
        ),
        (
            InvestigationState.DISCOVERING,
            InvestigationState.ANALYZING,
        ),
        (
            InvestigationState.AWAITING_APPROVAL,
            InvestigationState.ANALYZING,
        ),
    ],
)
def test_valid_transition(
    current: InvestigationState,
    target: InvestigationState,
) -> None:
    investigation = Investigation(
        name="Authorized assessment",
        objective="Inspect local lab",
        state=current,
    )

    assert investigation.can_transition_to(target)

    updated = investigation.transition_to(target)

    assert updated.state is target
    assert investigation.state is current


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (
            InvestigationState.CREATED,
            InvestigationState.COMPLETED,
        ),
        (
            InvestigationState.CREATED,
            InvestigationState.VALIDATING,
        ),
        (
            InvestigationState.DISCOVERING,
            InvestigationState.VALIDATING,
        ),
        (
            InvestigationState.SCOPED,
            InvestigationState.COMPLETED,
        ),
        (
            InvestigationState.CREATED,
            InvestigationState.CREATED,
        ),
    ],
)
def test_invalid_transitions_are_rejected(
    current: InvestigationState,
    target: InvestigationState,
) -> None:
    investigation = Investigation(
        name="Authorized assessment",
        objective="Inspect local lab",
        state=current,
    )

    assert not investigation.can_transition_to(target)

    with pytest.raises(
        InvalidInvestigationTransitionError,
        match="Invalid investigation transition",
    ):
        investigation.transition_to(target)


@pytest.mark.parametrize(
    "state",
    [
        InvestigationState.COMPLETED,
        InvestigationState.FAILED,
        InvestigationState.CANCELLED,
    ],
)
def test_terminal_states_cannot_restart(
    state: InvestigationState,
) -> None:
    investigation = Investigation(
        name="Ended investigation",
        objective="Inspect local lab",
        state=state,
    )

    assert investigation.is_terminal

    for target in InvestigationState:
        assert not investigation.can_transition_to(target)

        with pytest.raises(InvalidInvestigationTransitionError):
            investigation.transition_to(target)


@pytest.mark.parametrize(
    "state",
    [
        InvestigationState.CREATED,
        InvestigationState.SCOPED,
        InvestigationState.DISCOVERING,
        InvestigationState.AWAITING_APPROVAL,
        InvestigationState.VALIDATING,
        InvestigationState.ANALYZING,
    ],
)
def test_non_terminal_states_allow_safe_exit(
    state: InvestigationState,
) -> None:
    investigation = Investigation(
        name="Authorized assessment",
        objective="Inspect local lab",
        state=state,
    )

    assert investigation.can_transition_to(InvestigationState.FAILED)
    assert investigation.can_transition_to(InvestigationState.CANCELLED)


def test_transition_preserves_identity_and_timestamp(
    investigation: Investigation,
) -> None:
    updated = investigation.transition_to(InvestigationState.SCOPED)

    assert updated.id == investigation.id
    assert updated.created_at == investigation.created_at
    assert updated.name == investigation.name
    assert updated.objective == investigation.objective

    assert investigation.state is InvestigationState.CREATED
    assert updated.state is InvestigationState.SCOPED


def test_complete_investigation_lifecycle(
    investigation: Investigation,
) -> None:
    states = [
        InvestigationState.SCOPED,
        InvestigationState.DISCOVERING,
        InvestigationState.AWAITING_APPROVAL,
        InvestigationState.VALIDATING,
        InvestigationState.ANALYZING,
        InvestigationState.COMPLETED,
    ]

    current = investigation

    for state in states:
        current = current.transition_to(state)

    assert current.is_terminal
    assert current.state is InvestigationState.COMPLETED
    assert current.id == investigation.id


def test_invalid_state_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Investigation.model_validate(
            {
                "name": "Local assessment",
                "objective": "Inspect local lab",
                "state": "invalid_state",
            }
        )


def test_investigation_serialization_round_trip(
    investigation: Investigation,
) -> None:
    restored = Investigation.model_validate_json(investigation.model_dump_json())

    assert restored == investigation


@pytest.mark.parametrize(
    "target",
    [
        "scoped",
        "completed",
        "unknown",
        1,
        True,
        None,
    ],
)
def test_untyped_transition_target_is_rejected(
    investigation: Investigation,
    target: object,
) -> None:
    assert not investigation.can_transition_to(target)

    with pytest.raises(
        InvalidInvestigationTransitionError,
        match="target must be an InvestigationState",
    ):
        investigation.transition_to(target)
