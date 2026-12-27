"""Domain contracts for human approval decisions."""

from datetime import datetime
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from prohori_ai.domain.common import (
    TimestampedModel,
    new_id,
    normalize_utc,
    require_exact_string,
    utc_now,
)

ApprovalDecision = Literal["approved", "rejected"]


def new_approval_id() -> str:
    """Generate a unique approval identifier."""
    return str(new_id())


class ApprovalRecord(TimestampedModel):
    """Immutable record of a human authorization decision."""

    approval_id: str = Field(
        default_factory=new_approval_id,
        min_length=1,
        max_length=200,
        strict=True,
    )

    investigation_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        strict=True,
    )

    action: str = Field(
        min_length=1,
        max_length=200,
        strict=True,
    )

    decision: ApprovalDecision

    approver: str = Field(
        min_length=1,
        max_length=200,
        strict=True,
    )

    scope: str = Field(
        min_length=1,
        max_length=2_000,
        strict=True,
    )

    reason: str | None = Field(
        default=None,
        min_length=1,
        max_length=2_000,
        strict=True,
    )

    created_at: datetime = Field(
        default_factory=utc_now,
    )

    expires_at: datetime

    @field_validator("action", "scope", mode="before")
    @classmethod
    def validate_exact_binding(cls, value: object) -> str:
        """Reject ambiguous action and scope values."""
        if not isinstance(value, str):
            raise ValueError("action and scope must be strings")

        return require_exact_string(value)

    @field_validator("approval_id", "approver", mode="before")
    @classmethod
    def validate_identity(cls, value: object) -> str:
        """Require exact approval and approver identities."""
        return require_exact_string(value)

    @field_validator("investigation_id", mode="before")
    @classmethod
    def validate_investigation_identity(
        cls,
        value: object,
    ) -> str | None:
        """Validate the optional investigation identity."""
        if value is None:
            return None

        return require_exact_string(value)

    @field_validator("expires_at")
    @classmethod
    def validate_expiration_timezone(
        cls,
        value: datetime,
    ) -> datetime:
        """Require a timezone-aware expiration timestamp."""
        return normalize_utc(value)

    @model_validator(mode="after")
    def validate_expiration_order(self) -> Self:
        """Require expiration to follow record creation."""
        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be later than created_at")

        return self

    @property
    def is_approved(self) -> bool:
        """Return whether the recorded decision is approved."""
        return self.decision == "approved"

    def is_expired(self, at: datetime) -> bool:
        """Determine expiration at an explicit timestamp."""
        current_time = normalize_utc(at)

        return current_time >= self.expires_at

    def is_valid_at(self, at: datetime) -> bool:
        """Check the decision and its validity window."""
        current_time = normalize_utc(at)

        return (
            self.is_approved and self.created_at <= current_time and current_time < self.expires_at
        )

    def matches(
        self,
        *,
        investigation_id: str,
        action: str,
        scope: str,
        at: datetime,
    ) -> bool:
        """Check exact record binding and temporal validity."""
        return (
            self.is_valid_at(at)
            and self.investigation_id is not None
            and self.investigation_id == investigation_id
            and self.action == action
            and self.scope == scope
        )
