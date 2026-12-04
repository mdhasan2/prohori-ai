import json
from datetime import UTC, datetime
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from prohori_ai.agents.red.poc_discovery import RedPoCDiscoveryAgent
from prohori_ai.application.demo_exposures import demo_php_exposure
from prohori_ai.application.local_workflow import Runtime
from prohori_ai.domain.poc_discovery import PoCCandidate, PoCSearchResult
from prohori_ai.infrastructure.mcp_poc_catalog import McpPoCCatalog
from prohori_ai.interfaces.api import create_app
from prohori_ai.mcp.pocs.server import create_poc_catalog_server

CVE = "CVE-2026-109618"


def fixture_search(cve_id: str, page: int) -> dict[str, object]:
    assert cve_id == CVE
    assert page == 1
    return {
        "total_count": 2,
        "incomplete_results": False,
        "items": [
            {"full_name": "example/second"},
            {"full_name": "example/first"},
        ],
    }


@pytest.mark.anyio
async def test_mcp_catalog_to_red_agent_creates_only_review_proposals() -> None:
    server = create_poc_catalog_server(fixture_search)
    agent = RedPoCDiscoveryAgent(McpPoCCatalog(server))

    result = await agent.discover(
        demo_php_exposure(),
        allowlisted_asset_ids=frozenset({"demo-php-app"}),
    )

    assert result.search_complete
    assert [p.candidate.repository for p in result.proposals] == [
        "example/first",
        "example/second",
    ]
    assert all(p.status == "review_required" for p in result.proposals)
    assert all(p.exposure_evidence_id == "demo-php-8.4.26-fixture" for p in result.proposals)


@pytest.mark.anyio
async def test_snapshot_hash_covers_each_sorted_candidate() -> None:
    capture_at = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
    server = create_poc_catalog_server(fixture_search)
    agent = RedPoCDiscoveryAgent(
        McpPoCCatalog(server),
        clock=lambda: capture_at,
    )

    review = await agent.discover(
        demo_php_exposure(),
        allowlisted_asset_ids=frozenset({"demo-php-app"}),
    )

    payload = {
        "exposure": review.exposure.model_dump(mode="json"),
        "candidates": [proposal.candidate.model_dump(mode="json") for proposal in review.proposals],
        "search_complete": True,
    }
    expected = sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    assert review.captured_at == capture_at
    assert [p.candidate.repository for p in review.proposals] == [
        "example/first",
        "example/second",
    ]
    assert review.snapshot_sha256 == expected


def empty_search(cve_id: str, page: int) -> dict[str, object]:
    assert cve_id == CVE
    assert page == 1
    return {
        "total_count": 0,
        "incomplete_results": False,
        "items": [],
    }


@pytest.mark.anyio
async def test_empty_search_still_produces_a_snapshot() -> None:
    agent = RedPoCDiscoveryAgent(McpPoCCatalog(create_poc_catalog_server(empty_search)))

    review = await agent.discover(
        demo_php_exposure(),
        allowlisted_asset_ids=frozenset({"demo-php-app"}),
    )

    assert review.proposals == ()
    assert review.search_complete
    assert len(review.snapshot_sha256) == 64
