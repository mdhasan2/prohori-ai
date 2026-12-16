from datetime import UTC, datetime

import pytest

from prohori_ai.agents.red.models import (
    AssetKind,
    ObservedAsset,
)
from prohori_ai.infrastructure.asset_context_observer import (
    AssetRegistryObserver,
)
from prohori_ai.mcp.assets.registry import (
    Asset,
    AssetRegistry,
)

FIXED_TIME = datetime(
    2026,
    12,
    14,
    12,
    0,
    tzinfo=UTC,
)


@pytest.mark.asyncio
async def test_observer_converts_allowlisted_registry_assets() -> None:
    registry = AssetRegistry(
        assets=(
            Asset(
                asset_id="lab-api",
                name="Path-traversal lab",
                base_url="http://127.0.0.1:18080",
                environment="local-lab",
                allowed_checks=(
                    "path_traversal",
                    "path_traversal",
                ),
                asset_kind="api",
            ),
        ),
        relationships=(),
    )

    observer = AssetRegistryObserver(
        registry,
        clock=lambda: FIXED_TIME,
    )

    result = await observer.observe_assets()

    assert result == (
        ObservedAsset(
            asset_id="lab-api",
            kind=AssetKind.API,
            hostname="127.0.0.1",
            port=18080,
            scheme="http",
            observed_at=FIXED_TIME,
            allowed_checks=("path_traversal",),
        ),
    )

    @pytest.mark.asyncio
    async def test_observer_uses_default_https_port() -> None:
        registry = AssetRegistry(
            assets=(
                Asset(
                    asset_id="secure-api",
                    name="Secure API",
                    base_url="https://api.example.test",
                    environment="local-lab",
                    allowed_checks=("security_headers",),
                    asset_kind="api",
                ),
            ),
            relationships=(),
        )

        observer = AssetRegistryObserver(
            registry,
            clock=lambda: FIXED_TIME,
        )

        result = await observer.observe_assets()

        assert result[0].port == 443
        assert result[0].scheme == "https"


@pytest.mark.asyncio
async def test_observer_rejects_credentials_in_base_url() -> None:
    registry = AssetRegistry(
        assets=(
            Asset(
                asset_id="unsafe-api",
                name="Unsafe API",
                base_url=("https://operator:secret@api.example.test"),
                environment="local-lab",
                allowed_checks=("security_headers",),
                asset_kind="api",
            ),
        ),
        relationships=(),
    )

    observer = AssetRegistryObserver(
        registry,
        clock=lambda: FIXED_TIME,
    )

    with pytest.raises(
        ValueError,
        match="contains credentials",
    ):
        await observer.observe_assets()
