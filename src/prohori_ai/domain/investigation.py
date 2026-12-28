from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from pydantic import Field

from prohori_ai.domain.common import (
    TimestampedModel,
    new_id,
    utc_now,
)


class InvestigationState(StrEnum):
    CREATED = "created"
    SCOPED = "scoped"
    DISCOVERING = "discovering"
    AWAITING_APPROVAL = "awaiting_approval"
    VALIDATING = "validating"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_STATES: frozenset[InvestigationState] = frozenset(
    {
        InvestigationState.COMPLETED,
        InvestigationState.FAILED,
        InvestigationState.CANCELLED,
    }
)

ALLOWED_TRANSITIONS: Mapping[
    InvestigationState,
    frozenset[InvestigationState],
] = MappingProxyType(
    {
        InvestigationState.CREATED: frozenset(
            {
                InvestigationState.SCOPED,
                InvestigationState.FAILED,
                InvestigationState.CANCELLED,
            }
        ),
        InvestigationState.SCOPED: frozenset(
            {
                InvestigationState.DISCOVERING,
                InvestigationState.FAILED,
                InvestigationState.CANCELLED,
            }
        ),
        InvestigationState.DISCOVERING: frozenset(
            {
                InvestigationState.AWAITING_APPROVAL,
                InvestigationState.ANALYZING,
                InvestigationState.FAILED,
                InvestigationState.CANCELLED,
            }
        ),
        InvestigationState.AWAITING_APPROVAL: frozenset(
            {
                InvestigationState.VALIDATING,
                InvestigationState.ANALYZING,
                InvestigationState.FAILED,
                InvestigationState.CANCELLED,
            }
        ),
        InvestigationState.VALIDATING: frozenset(
            {InvestigationState.ANALYZING, InvestigationState.FAILED, InvestigationState.CANCELLED}
        ),
        InvestigationState.ANALYZING: frozenset(
            {InvestigationState.COMPLETED, InvestigationState.FAILED, InvestigationState.CANCELLED}
        ),
        InvestigationState.COMPLETED: frozenset(),
        InvestigationState.FAILED: frozenset(),
        InvestigationState.CANCELLED: frozenset(),
    }
)


class InvalidInvestigationTransitionError(ValueError):
    """Raised when an investigation transition is invalid."""


class Investigation(TimestampedModel):
    id: UUID = Field(default_factory=new_id)
    name: str = Field(min_length=1, max_length=200)
    objective: str = Field(min_length=1, max_length=2_000)
    state: InvestigationState = InvestigationState.CREATED
    created_at: datetime = Field(default_factory=utc_now)

    @property
    def is_terminal(self) -> bool:
        """Return whether the investigation has ended."""
        return self.state in TERMINAL_STATES

    def can_transition_to(
        self,
        target: object,
    ) -> bool:
        """Determine whether a typed state transition is allowed."""
        if not isinstance(target, InvestigationState):
            return False

        return target in ALLOWED_TRANSITIONS[self.state]

    def transition_to(
        self,
        target: object,
    ) -> "Investigation":
        """Return a new investigation with a validated state."""
        if not isinstance(target, InvestigationState):
            raise InvalidInvestigationTransitionError(
                "Invalid investigation transition: target must be an InvestigationState"
            )

        if not self.can_transition_to(target):
            raise InvalidInvestigationTransitionError(
                f"Invalid investigation transition: {self.state.value} -> {target.value}"
            )

        return Investigation.model_validate(
            {
                **self.model_dump(),
                "state": target,
            }
        )
