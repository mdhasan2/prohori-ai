"""Shared primitives and validation contracts for domain models."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, field_validator


def new_id() -> UUID:
    """Generate a unique domain identifier."""
    return uuid4()


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def normalize_utc(value: datetime) -> datetime:
    """Reject naive timestamps and normalize aware timestamps."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")

    return value.astimezone(UTC)


def require_exact_string(value: object) -> str:
    """Reject empty, ambiguous or non-string identity values."""
    if not isinstance(value, str):
        raise ValueError("identity must be a string")

    if not value or value != value.strip():
        raise ValueError("identity must not be empty or contain surrounding whitespace")

    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError("identity must not contain control characters")

    return value


class DomainModel(BaseModel):
    """Base model for validated immutable domain records."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        validate_default=True,
        revalidate_instances="always",
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


class TimestampedModel(DomainModel):
    """Base model for timestamped domain records."""

    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        return normalize_utc(value)
