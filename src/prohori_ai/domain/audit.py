"""Structured and immutable domain audit events."""

from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Self
from uuid import UUID

from pydantic import (
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_serializer,
    field_validator,
    model_validator,
)

from prohori_ai.domain.common import (
    TimestampedModel,
    new_id,
    require_exact_string,
    utc_now,
)

AuditValue = StrictStr | StrictInt | StrictFloat | StrictBool | None


class AuditAction(StrEnum):
    """Standard domain audit action names."""

    INVESTIGATION_CREATED = "investigation.created"
    STATE_CHANGED = "investigation.state_changed"

    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_GRANTED = "approval.granted"
    APPROVAL_REJECTED = "approval.rejected"
    APPROVAL_EXPIRED = "approval.expired"

    VALIDATION_STARTED = "validation.started"
    VALIDATION_APPROVED = "validation.approved"
    VALIDATION_BLOCKED = "validation.blocked"
    VALIDATION_COMPLETED = "validation.completed"

    EVIDENCE_CAPTURED = "evidence.captured"

    FINDING_CREATED = "finding.created"
    FINDING_CONFIRMED = "finding.confirmed"

    ACTION_BLOCKED = "action.blocked"
    EMERGENCY_STOP = "system.emergency_stop"


SENSITIVE_METADATA_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "secret",
        "client_secret",
        "token",
        "access_token",
        "refresh_token",
        "api_key",
        "private_key",
        "authorization",
        "cookie",
        "set_cookie",
        "credentials",
    }
)


def normalize_metadata_key(key: str) -> str:
    """Normalize metadata keys for sensitive-key checks."""
    return key.strip().lower().replace("-", "_").replace(" ", "_")


class AuditEvent(TimestampedModel):
    """Immutable structured record of a domain event."""

    event_id: UUID = Field(
        default_factory=new_id,
    )

    investigation_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        strict=True,
    )

    actor: str = Field(
        min_length=1,
        max_length=200,
        strict=True,
    )

    action: str = Field(
        min_length=1,
        max_length=200,
        strict=True,
    )

    subject: str = Field(
        min_length=1,
        max_length=500,
        strict=True,
    )
    correlation_id: str = Field(
        min_length=1,
        max_length=200,
        strict=True,
    )

    details: Mapping[str, AuditValue] = Field(
        default_factory=dict,
    )

    created_at: datetime = Field(
        default_factory=utc_now,
    )

    @field_validator("actor", "subject", mode="before")
    @classmethod
    def validate_structured_identity(
        cls,
        value: object,
    ) -> str:
        """Require a structured type:identifier identity."""
        identity = require_exact_string(value)

        identity_type, separator, identifier = identity.partition(":")

        if not separator or not identity_type.strip() or not identifier:
            raise ValueError("identity must use type:identifier format")

        require_exact_string(identity_type)
        require_exact_string(identifier)

        return identity

    @field_validator("action", "correlation_id", mode="before")
    @classmethod
    def validate_exact_identity(cls, value: object) -> str:
        """Reject ambiguous event names and correlation identifiers."""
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

    @field_validator("details", mode="before")
    @classmethod
    def validate_raw_investigation_metadata(
        cls,
        value: object,
    ) -> object:
        """Validate investigation metadata before string normalization."""
        if not isinstance(value, Mapping):
            return value

        if "investigation_id" not in value:
            return value

        metadata_id = value["investigation_id"]

        if not isinstance(metadata_id, str) or not metadata_id.strip():
            raise ValueError("metadata investigation_id must be a non-empty string")

        require_exact_string(metadata_id)

        return value

    @field_validator("details")
    @classmethod
    def validate_details(
        cls,
        value: Mapping[str, AuditValue],
    ) -> Mapping[str, AuditValue]:
        """Validate scalar metadata and prevent mutation."""
        validated: dict[str, AuditValue] = {}

        for key, item in value.items():
            normalized_key = normalize_metadata_key(key)

            if not normalized_key:
                raise ValueError("audit metadata keys must not be empty")

            if len(key) > 200:
                raise ValueError("audit metadata keys must not exceed 200 characters")

            if normalized_key in SENSITIVE_METADATA_KEYS:
                raise ValueError("sensitive audit metadata keys are not allowed")

            if isinstance(item, str) and len(item) > 2_000:
                raise ValueError("audit metadata values must not exceed 2000 characters")

            validated[key] = item

        return MappingProxyType(validated)

    @model_validator(mode="after")
    def validate_investigation_binding(self) -> Self:
        """Reject conflicting investigation associations."""
        if "investigation_id" not in self.details:
            return self

        metadata_id = self.details["investigation_id"]

        if not isinstance(metadata_id, str) or not metadata_id.strip():
            raise ValueError("metadata investigation_id must be a non-empty string")

        require_exact_string(metadata_id)

        if self.investigation_id is not None and metadata_id != self.investigation_id:
            raise ValueError("investigation_id conflicts with audit metadata")

        return self

    @field_serializer("details")
    def serialize_details(
        self,
        value: Mapping[str, AuditValue],
    ) -> dict[str, AuditValue]:
        """Serialize immutable metadata as an ordinary dictionary."""
        return dict(value)

    @property
    def actor_type(self) -> str:
        """Return the actor category."""
        return self.actor.partition(":")[0]

    @property
    def actor_id(self) -> str:
        """Return the actor identifier."""
        return self.actor.partition(":")[2]

    @property
    def subject_type(self) -> str:
        """Return the subject category."""
        return self.subject.partition(":")[0]

    @property
    def subject_id(self) -> str:
        """Return the subject identifier."""
        return self.subject.partition(":")[2]

    @property
    def effective_investigation_id(self) -> str | None:
        """Return the explicit or legacy investigation identity."""
        if self.investigation_id is not None:
            return self.investigation_id

        metadata_id = self.details.get("investigation_id")

        if isinstance(metadata_id, str):
            return metadata_id

        return None
