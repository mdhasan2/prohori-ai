"""Tests for evidence and provenance domain models."""

import hashlib
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from prohori_ai.domain.evidence import (
    Evidence,
    EvidenceProvenance,
    EvidenceSourceType,
)

NOW = datetime.now(UTC)

INVESTIGATION_ID = UUID("00000000-0000-0000-0000-000000000002")


@pytest.fixture
def provenance() -> EvidenceProvenance:
    return EvidenceProvenance(
        source_type=EvidenceSourceType.TOOL,
        source_name="security-testing-mcp",
        source_version="1.0.0",
        captured_at=NOW,
        locator="lab-api:/files/readme.txt",
    )


@pytest.fixture
def evidence(
    provenance: EvidenceProvenance,
) -> Evidence:
    digest = hashlib.sha256(b"sample evidence").hexdigest()

    return Evidence(
        investigation_id=INVESTIGATION_ID,
        summary="Local lab file observation",
        provenance=provenance,
        sha256=digest,
        created_at=NOW,
    )


def test_create_evidence(evidence: Evidence) -> None:
    assert isinstance(evidence.id, UUID)
    assert evidence.id.version == 4
    assert evidence.investigation_id == INVESTIGATION_ID
    assert evidence.sha256 is not None
    assert len(evidence.sha256) == 64


def test_evidence_has_valid_provenance(
    evidence: Evidence,
) -> None:
    assert evidence.provenance.source_name == "security-testing-mcp"
    assert evidence.provenance.locator == "lab-api:/files/readme.txt"


@pytest.mark.parametrize(
    "digest",
    [
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "+" + "a" * 63,
        "-" + "a" * 63,
        "a" * 31 + "_" + "a" * 32,
        " " + "a" * 64,
        "a" * 64 + " ",
        "a" * 64 + "\n",
        "0x" + "a" * 62,
        "",
        123,
        b"a" * 64,
    ],
)
def test_invalid_sha256_is_rejected(
    evidence: Evidence,
    digest: object,
) -> None:
    payload = evidence.model_dump()
    payload["sha256"] = digest

    with pytest.raises(
        ValidationError,
        match="sha256",
    ):
        Evidence.model_validate(payload)


def test_uppercase_sha256_is_normalized(
    evidence: Evidence,
) -> None:
    payload = evidence.model_dump()
    payload["sha256"] = "A" * 64

    restored = Evidence.model_validate(payload)

    assert restored.sha256 == "a" * 64


def test_evidence_can_omit_sha256(
    evidence: Evidence,
) -> None:
    payload = evidence.model_dump()
    payload["sha256"] = None

    restored = Evidence.model_validate(payload)

    assert restored.sha256 is None


def test_naive_capture_timestamp_is_rejected(
    provenance: EvidenceProvenance,
) -> None:
    payload = provenance.model_dump()
    payload["captured_at"] = datetime(2026, 1, 1)

    with pytest.raises(
        ValidationError,
        match="timezone-aware",
    ):
        EvidenceProvenance.model_validate(payload)


def test_capture_timestamp_is_normalized_to_utc(
    provenance: EvidenceProvenance,
) -> None:
    payload = provenance.model_dump()

    payload["captured_at"] = datetime(
        2026,
        1,
        1,
        12,
        tzinfo=timezone(timedelta(hours=-5)),
    )

    restored = EvidenceProvenance.model_validate(payload)

    assert restored.captured_at == datetime(2026, 1, 1, 17, tzinfo=UTC)
    assert restored.captured_at.tzinfo is UTC


@pytest.mark.parametrize(
    "field",
    ["source_name", "locator"],
)
def test_empty_provenance_fields_are_rejected(
    provenance: EvidenceProvenance,
    field: str,
) -> None:
    payload = provenance.model_dump()
    payload[field] = "   "

    with pytest.raises(ValidationError):
        EvidenceProvenance.model_validate(payload)


def test_invalid_source_type_is_rejected(
    provenance: EvidenceProvenance,
) -> None:
    payload = provenance.model_dump()
    payload["source_type"] = "unknown"

    with pytest.raises(ValidationError):
        EvidenceProvenance.model_validate(payload)


def test_extra_evidence_fields_are_rejected(
    evidence: Evidence,
) -> None:
    payload = evidence.model_dump()
    payload["unexpected_field"] = True

    with pytest.raises(
        ValidationError,
        match="extra_forbidden",
    ):
        Evidence.model_validate(payload)


def test_evidence_is_frozen(
    evidence: Evidence,
) -> None:
    with pytest.raises(
        ValidationError,
        match="frozen",
    ):
        evidence.summary = "Modified evidence"


def test_provenance_is_frozen(
    provenance: EvidenceProvenance,
) -> None:
    with pytest.raises(
        ValidationError,
        match="frozen",
    ):
        provenance.locator = "different-locator"


def test_evidence_serialization_round_trip(
    evidence: Evidence,
) -> None:
    restored = Evidence.model_validate_json(evidence.model_dump_json())

    assert restored == evidence
    assert restored.provenance == evidence.provenance
