from prohori_ai.agents.red.models import ObservedAsset
from prohori_ai.agents.red.ports import AssetObservationPort


async def observe_assets(
    asset_context: AssetObservationPort,
) -> tuple[ObservedAsset, ...]:
    """Return a stable, duplicate-free trusted asset snapshot."""

    observed = await asset_context.observe_assets()

    asset_ids = [asset.asset_id for asset in observed]

    if len(asset_ids) != len(set(asset_ids)):
        raise ValueError(
            "Asset Context returned duplicate asset identifiers",
        )

    return tuple(
        sorted(
            observed,
            key=lambda asset: asset.asset_id,
        )
    )
