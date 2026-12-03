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
