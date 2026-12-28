"""Tests for deterministic risk assessment."""

from typing import cast

import pytest
from pydantic import ValidationError

from prohori_ai.domain.risk import (
    RiskAssessment,
    RiskSeverity,
    severity_from_score,
)


@pytest.mark.parametrize(
    ("likelihood", "impact", "expected_score", "severity"),
    [
        (1, 1, 1, RiskSeverity.INFORMATIONAL),
        (1, 2, 2, RiskSeverity.LOW),
        (2, 2, 4, RiskSeverity.LOW),
        (1, 5, 5, RiskSeverity.MEDIUM),
        (3, 3, 9, RiskSeverity.MEDIUM),
        (2, 5, 10, RiskSeverity.HIGH),
        (3, 4, 12, RiskSeverity.HIGH),
        (4, 4, 16, RiskSeverity.HIGH),
        (4, 5, 20, RiskSeverity.CRITICAL),
        (5, 5, 25, RiskSeverity.CRITICAL),
    ],
)
def test_risk_severity(
    likelihood: int,
    impact: int,
    expected_score: int,
    severity: RiskSeverity,
) -> None:
    risk = RiskAssessment(
        likelihood=likelihood,
        impact=impact,
        severity=severity,
    )

    assert risk.score == expected_score
    assert risk.severity is severity


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (1, RiskSeverity.INFORMATIONAL),
        (2, RiskSeverity.LOW),
        (4, RiskSeverity.LOW),
        (5, RiskSeverity.MEDIUM),
        (9, RiskSeverity.MEDIUM),
        (10, RiskSeverity.HIGH),
        (16, RiskSeverity.HIGH),
        (17, RiskSeverity.CRITICAL),
        (25, RiskSeverity.CRITICAL),
    ],
)
def test_severity_score_boundaries(
    score: int,
    expected: RiskSeverity,
) -> None:
    assert severity_from_score(score) is expected


@pytest.mark.parametrize("score", [-1, 0, 26])
def test_invalid_risk_score_is_rejected(
    score: int,
) -> None:
    with pytest.raises(
        ValueError,
        match="risk score",
    ):
        severity_from_score(score)


@pytest.mark.parametrize(
    ("likelihood", "impact"),
    [
        (0, 3),
        (6, 3),
        (3, 0),
        (3, 6),
        (-1, 3),
        (3, -1),
    ],
)
def test_invalid_risk_ranges_are_rejected(
    likelihood: int,
    impact: int,
) -> None:
    with pytest.raises(ValueError):
        RiskAssessment(
            likelihood=likelihood,
            impact=impact,
            severity=RiskSeverity.MEDIUM,
        )


@pytest.mark.parametrize("value", ["3", 3.0, True, False, None])
@pytest.mark.parametrize(
    "field",
    ["likelihood", "impact"],
)
def test_risk_rejects_unsafe_coercion(
    field: str,
    value: object,
) -> None:
    payload = {
        "likelihood": 3,
        "impact": 3,
        "severity": RiskSeverity.MEDIUM,
        field: value,
    }

    with pytest.raises(ValidationError):
        RiskAssessment.model_validate(payload)


@pytest.mark.parametrize(
    ("likelihood", "impact", "severity"),
    [
        (5, 5, RiskSeverity.LOW),
        (1, 1, RiskSeverity.CRITICAL),
        (3, 4, RiskSeverity.MEDIUM),
        (2, 2, RiskSeverity.INFORMATIONAL),
    ],
)
def test_inconsistent_severity_is_rejected(
    likelihood: int,
    impact: int,
    severity: RiskSeverity,
) -> None:
    with pytest.raises(
        ValidationError,
        match="severity must be",
    ):
        RiskAssessment(
            likelihood=likelihood,
            impact=impact,
            severity=severity,
        )


def test_risk_assessment_derives_severity() -> None:
    risk = RiskAssessment.from_scores(
        likelihood=3,
        impact=4,
    )

    assert risk.score == 12
    assert risk.severity is RiskSeverity.HIGH


@pytest.mark.parametrize(
    "likelihood",
    range(1, 6),
)
@pytest.mark.parametrize(
    "impact",
    range(1, 6),
)
def test_all_valid_risk_combinations(
    likelihood: int,
    impact: int,
) -> None:
    risk = RiskAssessment.from_scores(
        likelihood=likelihood,
        impact=impact,
    )

    assert risk.score == likelihood * impact
    assert risk.severity is severity_from_score(risk.score)


def test_risk_serialization_round_trip() -> None:
    original = RiskAssessment.from_scores(
        likelihood=4,
        impact=5,
    )

    restored = RiskAssessment.model_validate_json(original.model_dump_json())

    assert restored == original
    assert restored.score == 20


@pytest.mark.parametrize(
    "value",
    [
        -1,
        0,
        6,
        "3",
        3.0,
        True,
        False,
        None,
    ],
)
def test_risk_factory_rejects_invalid_likelihood(
    value: object,
) -> None:
    with pytest.raises(ValidationError):
        RiskAssessment.from_scores(
            likelihood=cast(int, value),
            impact=3,
        )


@pytest.mark.parametrize(
    "value",
    [
        -1,
        0,
        6,
        "3",
        3.0,
        True,
        False,
        None,
    ],
)
def test_risk_factory_rejects_invalid_impact(
    value: object,
) -> None:
    with pytest.raises(ValidationError):
        RiskAssessment.from_scores(
            likelihood=3,
            impact=cast(int, value),
        )


def test_invalid_risk_instance_is_revalidated() -> None:
    risk = RiskAssessment.from_scores(
        likelihood=5,
        impact=5,
    )

    invalid = risk.model_copy(update={"severity": RiskSeverity.LOW})

    with pytest.raises(
        ValidationError,
        match="severity must be",
    ):
        RiskAssessment.model_validate(invalid)
