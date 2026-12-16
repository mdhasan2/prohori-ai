from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from prohori_ai.agents.red.models import (
    AssetKind,
    ObservedAsset,
)
from prohori_ai.agents.red.observation import observe_assets
from prohori_ai.agents.red.ports import AssetObservationPort


@pytest.fixture
def observed_at() -> datetime:
    return datetime(
        2026,
        12,
        14,
        12,
        0,
        tzinfo=UTC,
    )


@pytest.fixture
def api_asset(
    observed_at: datetime,
) -> ObservedAsset:
    return ObservedAsset(
        asset_id="lab-api",
        kind=AssetKind.API,
        hostname="127.0.0.1",
        port=18080,
        scheme="http",
        observed_at=observed_at,
        allowed_checks=("path_traversal",),
    )


@pytest.fixture
def php_asset(
    observed_at: datetime,
) -> ObservedAsset:
    return ObservedAsset(
        asset_id="demo-php-app",
        kind=AssetKind.WEB_SERVICE,
        hostname="127.0.0.1",
        port=18083,
        scheme="http",
        observed_at=observed_at,
        allowed_checks=("php_upload_progress_rce",),
    )


def asset_context(
    *assets: ObservedAsset,
) -> AsyncMock:
    context = AsyncMock(
        sepc=AssetObservationPort,
    )
    context.observe_assets.return_value = assets

    return context


@pytest.mark.asyncio
async def test_observe_assets_returns_stable_order(
    api_asset: ObservedAsset,
    php_asset: ObservedAsset,
) -> None:
    context = asset_context(
        api_asset,
        php_asset,
    )

    assets = await observe_assets(context)

    assert tuple(asset.asset_id for asset in assets) == (
        "demo-php-app",
        "lab-api",
    )

    context.observe_assets.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_observe_assets_handles_empty_scope() -> None:
    context = asset_context()

    assets = await observe_assets(context)

    assert assets == ()


@pytest.mark.asyncio
async def test_observe_assets_rejects_duplicate_ids(
    api_asset: ObservedAsset,
) -> None:
    context = asset_context(
        api_asset,
        api_asset,
    )

    with pytest.raises(
        ValueError,
        match="duplicate asset identifiers",
    ):
        await observe_assets(context)
