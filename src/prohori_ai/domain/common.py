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
    """Reject naive timestamsp and normalize aware timestamps."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")

    return value.astimezone(UTC)


class DomainModel(BaseModel):
    """Base model for immutable domain records"""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        validate_default=True,
    )


class TimestampedModel(DomainModel):
    """Base model for timestamped domain records."""

    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        return normalize_utc(value)
