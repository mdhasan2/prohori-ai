"""Local observation adapater for the trusted Asset Context registry."""

from collections.abc import Callable
from datetime import datetime
from urllib.parse import SplitResult, urlsplit

from prohori_ai.agents.red.models import (
    AssetKind,
    ObservedAsset,
)
from prohori_ai.domain.common import utc_now
from prohori_ai.mcp.assets.registry import (
    Asset,
    AssetRegistry,
)


class AssetRegistryObserver:
    """Convert allowlisted registry records into Red Agent observations.

    This adapter reads trusted configuration only. It does not contact,
    probe, scan, or otherwise interact with any target.
    """

    def __init__(
        self,
        registry: AssetRegistry,
        *,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._registry = registry
        self._clock = clock

    async def observe_assets(
        self,
    ) -> tuple[ObservedAsset, ...]:
        observed_at = self._clock()

        assets = sorted(
            self._registry.list_assets(),
            key=lambda asset: asset.asset_id,
        )

        return tuple(
            self._convert(
                asset,
                observed_at=observed_at,
            )
            for asset in assets
        )

    @staticmethod
    def _convert(
        asset: Asset,
        *,
        observed_at: datetime,
    ) -> ObservedAsset:
        endpoint = urlsplit(asset.base_url)

        AssetRegistryObserver._validate_endpoint(
            asset,
            endpoint,
        )

        hostname = endpoint.hostname

        if hostname is None:
            raise ValueError(
                f"Asset {asset.asset_id} has no hostname",
            )

        try:
            port = endpoint.port
        except ValueError as exc:
            raise ValueError(
                f"Asset {asset.asset_id} has an invalid port",
            ) from exc

        if port is None:
            port = 443 if endpoint.scheme == "https" else 80

        return ObservedAsset(
            asset_id=asset.asset_id,
            kind=AssetKind(asset.asset_kind),
            hostname=hostname,
            port=port,
            scheme=endpoint.scheme,
            observed_at=observed_at,
            allowed_checks=tuple(
                sorted(
                    set(asset.allowed_checks),
                )
            ),
        )

    @staticmethod
    def _validate_endpoint(
        asset: Asset,
        endpoint: SplitResult,
    ) -> None:
        if endpoint.scheme not in {
            "http",
            "https",
        }:
            raise ValueError(
                f"Asset {asset.asset_id} uses an unsupported scheme",
            )

        if endpoint.hostname is None:
            raise ValueError(
                f"Asset {asset.asset_id} has no hostname",
            )

        if endpoint.username is not None or endpoint.password is not None:
            raise ValueError(
                f"Asset {asset.asset_id} base URL contains credentials",
            )

        if endpoint.path not in {
            "",
            "/",
        }:
            raise ValueError(
                f"Asset {asset.asset_id} base URL must not contain a path",
            )

        if endpoint.query or endpoint.fragment:
            raise ValueError(
                f"Asset {asset.asset_id} base URL contains query or fragment data",
            )
