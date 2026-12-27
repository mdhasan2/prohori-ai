"""Tests for shared domain identifiers and timestamps."""

from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest
from pydantic import Field, ValidationError

from prohori_ai.domain.common import (
    DomainModel,
    TimestampedModel,
    new_id,
    normalize_utc,
    require_exact_string,
    utc_now,
)


def test_new_id_returns_uuid() -> None:
    assert isinstance(new_id(), UUID)


def test_new_id_returns_uuid4() -> None:
    assert new_id().version == 4


def test_new_ids_are_unique() -> None:
    identifiers = {new_id() for _ in range(100)}

    assert len(identifiers) == 100


def test_utc_now_is_timezone_aware() -> None:
    timestamp = utc_now()

    assert timestamp.tzinfo is UTC
    assert timestamp.utcoffset() == timedelta(0)


def test_normalize_utc_rejects_naive_timestamp() -> None:
    with pytest.raises(
        ValueError,
        match="timezone-aware",
    ):
        normalize_utc(datetime(2026, 1, 1))


def test_normalize_utc_converts_non_utc_timestamp() -> None:
    eastern = timezone(timedelta(hours=-5))

    timestamp = datetime(2026, 1, 1, 12, 0, tzinfo=eastern)

    result = normalize_utc(timestamp)

    assert result == datetime(2026, 1, 1, 17, 0, tzinfo=UTC)
    assert result.tzinfo is UTC


def test_timestamped_model_rejects_naive_timestamp() -> None:
    with pytest.raises(
        ValidationError,
        match="timezone-aware",
    ):
        TimestampedModel(
            created_at=datetime(2026, 1, 1),
        )


def test_timestamped_model_normalizes_to_utc() -> None:
    timestamp = datetime(
        2026,
        1,
        1,
        12,
        tzinfo=timezone(timedelta(hours=-5)),
    )

    model = TimestampedModel(created_at=timestamp)

    assert model.created_at.tzinfo is UTC
    assert model.created_at.hour == 17


def test_timestamped_model_is_frozen() -> None:
    model = TimestampedModel(created_at=utc_now())

    with pytest.raises(
        ValidationError,
        match="frozen",
    ):
        model.created_at = utc_now()


def test_domain_model_rejects_unknown_fileds() -> None:
    with pytest.raises(
        ValidationError,
        match="extra_forbidden",
    ):
        DomainModel.model_validate({"unexpected_field": True})


def test_invalid_default_timestamp_is_rejected() -> None:
    class InvalidTimestampModel(TimestampedModel):
        created_at: datetime = Field(
            default_factory=lambda: datetime(2026, 1, 1),
        )

    with pytest.raises(
        ValidationError,
        match="timezone-aware",
    ):
        InvalidTimestampModel()


def test_timestamp_serialization_round_trip() -> None:
    original = TimestampedModel(
        created_at=utc_now(),
    )

    restored = TimestampedModel.model_validate_json(original.model_dump_json())

    assert restored == original


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        " identity",
        "identity ",
        "identity\n",
        "identity\x00",
        "identity\x7f",
        123,
        True,
        None,
    ],
)
def test_invalid_exact_strings_are_rejected(value: object) -> None:
    with pytest.raises(ValueError):
        require_exact_string(value)


def test_exact_string_preserves_identity() -> None:
    assert require_exact_string("lab-api") == "lab-api"


def test_model_instances_are_revalidated() -> None:
    class ExampleModel(DomainModel):
        count: int = Field(ge=1, strict=True)

    valid = ExampleModel(count=1)

    invalid = valid.model_copy(update={"count": 0})

    with pytest.raises(ValidationError):
        ExampleModel.model_validate(invalid)


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_non_finite_values_are_rejected(value: float) -> None:
    class ExampleModel(DomainModel):
        amount: float

    with pytest.raises(ValidationError):
        ExampleModel(amount=value)


def test_validation_error_hides_raw_input() -> None:
    class ExampleModel(DomainModel):
        count: int = Field(strict=True)

    marker = "synthetic-sensitive-input"

    with pytest.raises(ValidationError) as error:
        ExampleModel.model_validate({"count": marker})

    assert marker not in str(error.value)
