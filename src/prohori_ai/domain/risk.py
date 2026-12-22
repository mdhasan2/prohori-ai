from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from prohori_ai.domain.common import DomainModel


class RiskSeverity(StrEnum):
    INFORMATIONAL = "informational"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


def severity_from_score(score: int) -> RiskSeverity:
    """Derive severity using the domain risk scoring policy."""
    if not 1 <= score <= 25:
        raise ValueError("risk score must be between 1 and 25")

    if score == 1:
        return RiskSeverity.INFORMATIONAL

    if score <= 4:
        return RiskSeverity.LOW

    if score <= 9:
        return RiskSeverity.MEDIUM

    if score <= 16:
        return RiskSeverity.HIGH

    return RiskSeverity.CRITICAL


class RiskAssessment(DomainModel):
    likelihood: int = Field(
        ge=1,
        le=5,
        strict=True,
    )

    impact: int = Field(
        ge=1,
        le=5,
        strict=True,
    )

    severity: RiskSeverity

    @property
    def score(self) -> int:
        """Calculate the deterministic risk score."""
        return self.likelihood * self.impact

    @model_validator(mode="after")
    def validate_severity(self) -> Self:
        """Reject severity inconsistent with the risk score."""
        expected = severity_from_score(self.score)

        if self.severity != expected:
            raise ValueError(f"severity must be {expected.value} for risk score {self.score}")

        return self

    @classmethod
    def from_scores(
        cls,
        likelihood: int,
        impact: int,
    ) -> Self:
        """Create an assessment with derived severity."""
        return cls(
            likelihood=likelihood,
            impact=impact,
            severity=severity_from_score(likelihood * impact),
        )
