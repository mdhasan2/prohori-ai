from prohori_ai.agents.red.poc_discovery import (
    PoCCatalogPort,
    RedPoCDiscoveryAgent,
)
from prohori_ai.application.demo_exposures import demo_php_exposure
from prohori_ai.application.inventory_service import InventoryService
from prohori_ai.domain.poc_discovery import DiscoveryReview, DiscoverySelection
from prohori_ai.infrastructure.cozybear_differential import (
    ASSET_ID,
    COMPOSE_SHA256,
    CVE_ID,
    REPOSITORY,
    REVISION,
)


class RedDiscoveryService:
    def __init__(
        self,
        catalog: PoCCatalogPort,
        inventory: InventoryService,
    ) -> None:
        self._agent = RedPoCDiscoveryAgent(catalog)
        self._inventory = inventory

    async def discover_demo_php(self) -> DiscoveryReview:
        allowed = frozenset(asset.asset_id for asset in self._inventory.list_assets())
        return await self._agent.discover(
            demo_php_exposure(),
            allowlisted_asset_ids=allowed,
        )

    async def select_demo_php(
        self,
        *,
        proposal_id: str,
        snapshot_sha256: str,
    ) -> DiscoverySelection:
        # Re-run the bounded MCP search on the server. No browser-supplied
        # repository, target URL, or Comopose file is accepted.
        review = await self.discover_demo_php()
        selected = self._agent.select(
            review,
            proposal_id=proposal_id,
            snapshot_sha256=snapshot_sha256,
        )

        allowed = {asset.asset_id for asset in self._inventory.list_assets()}
        if (
            selected.asset_id not in allowed
            or selected.asset_id != ASSET_ID
            or selected.cve_id != CVE_ID
            or selected.candidate.repository != REPOSITORY
            or selected.candidate.source_url != f"https://github.com/{REPOSITORY}"
        ):
            raise ValueError("PoC is not registered for this inventory asset")

        return DiscoverySelection(
            asset_id=selected.asset_id,
            cve_id=selected.cve_id,
            exposure_evidence_id=selected.exposure_evidence_id,
            proposal_id=selected.proposal_id,
            snapshot_sha256=review.snapshot_sha256,
            repository=REPOSITORY,
            lab_revision=REVISION,
            compose_sha256=COMPOSE_SHA256,
        )
