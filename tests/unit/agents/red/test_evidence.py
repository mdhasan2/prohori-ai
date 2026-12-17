from datetime import UTC, datetime
from hashlib import sha256
from unittest.mock import AsyncMock

import pytest

from prohori_ai.agents.red.evidence import (
    collect_passive_evidence,
)
from prohori_ai.agents.red.models import (
    EvidenceKind,
    EvidenceRecord,
    HypothesisKind,
    SecurityHypothesis,
)
from prohori_ai.agents.red.ports import PassiveEvidencePort


def digest(value: str) -> str:
    return sha256(
        value.encode("utf-8"),
    ).hexdigest()


# @pytest.fixture
# def observed_asset() -> ObservedAsset:
#     """Return an asset already exposed by trusted Asset Context."""
#     return ObservedAsset(
#         asset_id="lab-api",
#         kind=AssetKind.API,
#         hostname="lab-api.internal",
#         port=8000,
#         scheme="http",
#         observed_at=datetime(
#             2026,
#             10,
#             23,
#             12,
#             0,
#             tzinfo=UTC,
#         ),
#     )


@pytest.fixture
def header_hypothesis() -> SecurityHypothesis:
    return SecurityHypothesis(
        hypothesis_id="hyp-header-001",
        asset_id="lab-api",
        kind=HypothesisKind.MISSING_SECURITY_HEADER,
        rationale=("The observed API may be missing recommend HTTP security headers."),
    )


@pytest.fixture
def header_evidence(
    header_hypothesis: SecurityHypothesis,
) -> EvidenceRecord:
    summary = "HTTP response metadata does not include Content-Security-Policy."

    return EvidenceRecord(
        evidence_id="evidence-header-001",
        asset_id=header_hypothesis.asset_id,
        hypothesis_id=header_hypothesis.hypothesis_id,
        kind=EvidenceKind.PASSIVE_HTTP_METADATA,
        source="http_headers",
        summary=summary,
        collected_at=datetime(
            2026,
            12,
            15,
            12,
            10,
            tzinfo=UTC,
        ),
        collector="bounded_header_reader",
        content_sha256=digest(summary),
    )


@pytest.fixture
def second_header_evidence(
    header_hypothesis: SecurityHypothesis,
) -> EvidenceRecord:
    summary = "HTTP response metadata includes X-Content-Type-Options."

    return EvidenceRecord(
        evidence_id="evidence-header-002",
        asset_id=header_hypothesis.asset_id,
        hypothesis_id=header_hypothesis.hypothesis_id,
        kind=EvidenceKind.PASSIVE_HTTP_METADATA,
        source="http_headers",
        summary=summary,
        collected_at=datetime(
            2026,
            12,
            15,
            12,
            11,
            tzinfo=UTC,
        ),
        collector="bounded_header_reader",
        content_sha256=digest(summary),
    )


def evidence_port(
    *records: EvidenceRecord,
) -> AsyncMock:
    port = AsyncMock(
        spec=PassiveEvidencePort,
    )
    port.collect.return_value = records

    return port


@pytest.mark.asyncio
async def test_evidence_is_bound_and_ordered(
    header_hypothesis: SecurityHypothesis,
    header_evidence: EvidenceRecord,
    second_header_evidence: EvidenceRecord,
) -> None:

    port = evidence_port(
        second_header_evidence,
        header_evidence,
    )

    evidence = await collect_passive_evidence(
        port,
        asset_id=header_hypothesis.asset_id,
        hypothesis=header_hypothesis,
    )

    assert tuple(item.evidence_id for item in evidence) == (
        "evidence-header-001",
        "evidence-header-002",
    )


@pytest.mark.asyncio
async def test_evidence_rejects_different_asset(
    header_hypothesis: SecurityHypothesis,
    header_evidence: EvidenceRecord,
) -> None:
    mismatched = header_evidence.model_copy(
        update={
            "asset_id": "other-api",
        }
    )

    port = evidence_port(mismatched)

    with pytest.raises(
        ValueError,
        match="different asset",
    ):
        await collect_passive_evidence(
            port,
            asset_id=header_hypothesis.asset_id,
            hypothesis=header_hypothesis,
        )


@pytest.mark.asyncio
async def test_evidence_rejects_active_results(
    header_hypothesis: SecurityHypothesis,
    header_evidence: EvidenceRecord,
) -> None:
    active = header_evidence.model_copy(
        update={
            "kind": EvidenceKind.ACTIVE_VALIDATION,
        }
    )

    port = evidence_port(active)

    with pytest.raises(
        ValueError,
        match="active result",
    ):
        await collect_passive_evidence(
            port,
            asset_id=header_hypothesis.asset_id,
            hypothesis=header_hypothesis,
        )


@pytest.mark.asyncio
async def test_evidence_rejects_missing_digest(
    header_hypothesis: SecurityHypothesis,
    header_evidence: EvidenceRecord,
) -> None:
    missing_digest = header_evidence.model_copy(
        update={
            "content_sha256": None,
        }
    )

    port = evidence_port(missing_digest)

    with pytest.raises(
        ValueError,
        match="digest is missing",
    ):
        await collect_passive_evidence(
            port,
            asset_id=header_hypothesis.asset_id,
            hypothesis=header_hypothesis,
        )


@pytest.mark.asyncio
async def test_evidence_rejects_duplicate_ids(
    header_hypothesis: SecurityHypothesis,
    header_evidence: EvidenceRecord,
) -> None:
    port = evidence_port(
        header_evidence,
        header_evidence,
    )

    with pytest.raises(
        ValueError,
        match="duplicate identifiers",
    ):
        await collect_passive_evidence(
            port,
            asset_id=header_hypothesis.asset_id,
            hypothesis=header_hypothesis,
        )
