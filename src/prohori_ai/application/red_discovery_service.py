from prohori_ai.agents.red.poc_discovery import (
    PoCCatalogPort,
    RedPoCDiscoveryAgent,
)
from prohori_ai.application.demo_exposures import demo_php_exposure
from prohori_ai.application.inventory_service import InventoryService
from prohori_ai.domain.poc_discovery import DiscoveryReview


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
