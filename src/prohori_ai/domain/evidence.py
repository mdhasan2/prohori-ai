import re
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import Field, field_validator

from prohori_ai.domain.common import (
    DomainModel,
    TimestampedModel,
    new_id,
    normalize_utc,
    utc_now,
)

SHA256_PATTERN = re.compile(r"[0-9a-fA-F]{64}")


class EvidenceSourceType(StrEnum):
    TOOL = "tool"
    AGENT = "agent"
    HUMAN = "human"
    SYSTEM = "system"


class EvidenceProvenance(DomainModel):
    source_type: EvidenceSourceType
    source_name: str = Field(min_length=1, max_length=200)
    source_version: str | None = Field(
        default=None,
        max_length=100,
    )
    captured_at: datetime
    locator: str = Field(min_length=1, max_length=2_000)

    @field_validator("captured_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        return normalize_utc(value)


class Evidence(TimestampedModel):
    id: UUID = Field(default_factory=new_id)
    investigation_id: UUID

    summary: str = Field(
        min_length=1,
        max_length=4_000,
    )

    provenance: EvidenceProvenance

    sha256: str | None = None

    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("sha256", mode="before")
    @classmethod
    def validate_sha256(
        cls,
        value: str | None,
    ) -> str | None:
        """Require a cannonical SHA-256 hexadecimal digest."""
        if value is None:
            return None

        if not isinstance(value, str):
            raise ValueError("sha256 must be a string")

        if SHA256_PATTERN.fullmatch(value) is None:
            raise ValueError("sha256 must contain exactly 64 hexadecimal characters")

        return value.lower()
