from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from prohori_ai.domain.common import (
    TimestampedModel,
    new_id,
    utc_now,
)
from prohori_ai.domain.risk import RiskAssessment


class FindingStatus(StrEnum):
    CANDIDATE = "candidate"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    ACCEPTED_RISK = "accepted_risk"
    REMEDIATED = "remediated"


EVIDENCE_REQUIRED_STATUSES: frozenset[FindingStatus] = frozenset(
    {
        FindingStatus.CONFIRMED,
        FindingStatus.ACCEPTED_RISK,
        FindingStatus.REMEDIATED,
    }
)


class Finding(TimestampedModel):
    id: UUID = Field(default_factory=new_id)
    investigation_id: UUID

    title: str = Field(
        min_length=1,
        max_length=300,
    )

    description: str = Field(
        min_length=1,
        max_length=10_000,
    )

    status: FindingStatus = FindingStatus.CANDIDATE

    evidence_ids: tuple[UUID, ...] = ()

    risk: RiskAssessment | None = None

    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("evidence_ids")
    @classmethod
    def validate_unique_evidence(
        cls,
        value: tuple[UUID, ...],
    ) -> tuple[UUID, ...]:
        """Prevent duplicate evidence references."""
        if len(value) != len(set(value)):
            raise ValueError("evidence_ids must contain unique identifiers")

        return value

    @model_validator(mode="after")
    def validate_evidence_requirement(self) -> Self:
        """Require evidence for established findings."""
        if self.status in EVIDENCE_REQUIRED_STATUSES and not self.evidence_ids:
            raise ValueError(f"{self.status.value} findings require supporting evidence")

        return self
