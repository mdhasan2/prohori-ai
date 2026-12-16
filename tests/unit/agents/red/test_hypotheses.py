from datetime import UTC, datetime
from hashlib import sha256

import pytest

from prohori_ai.agents.red.hypotheses import (
    DeterministicHypothesisGenerator,
)
from prohori_ai.agents.red.models import (
    AssetKind,
    HypothesisKind,
    HypothesisStatus,
    ObservedAsset,
)


@pytest.fixture
def observe_asset() -> ObservedAsset:
    return ObservedAsset(
        asset_id="lab-api",
        kind=AssetKind.API,
        hostname="127.0.0.1",
        port=18080,
        scheme="http",
        observed_at=datetime(
            2026,
            12,
            14,
            12,
            0,
            tzinfo=UTC,
        ),
        allowed_checks=(
            "php_upload_progress_rce",
            "unsupported_checks",
            "path_traversal",
            "path_traversal",
        ),
    )


@pytest.mark.asyncio
async def test_generate_returns_supported_hypotheses_only(
    observe_asset: ObservedAsset,
) -> None:
    generator = DeterministicHypothesisGenerator()

    hypotheses = await generator.generate(
        observe_asset,
    )

    assert tuple(hypothesis.kind for hypothesis in hypotheses) == (
        HypothesisKind.PATH_TRAVERSAL,
        HypothesisKind.PHP_UPLOAD_PROGRESS_RCE,
    )

    assert all(hypothesis.asset_id == observe_asset.asset_id for hypothesis in hypotheses)

    assert all(hypothesis.status is HypothesisStatus.PROPOSED for hypothesis in hypotheses)


@pytest.mark.asyncio
async def test_generate_is_deterministic(
    observe_asset: ObservedAsset,
) -> None:
    generator = DeterministicHypothesisGenerator()

    first = await generator.generate(
        observe_asset,
    )
    second = await generator.generate(
        observe_asset,
    )

    assert first == second

    expected_path_id = sha256(
        b"lab-api|path_traversal",
    ).hexdigest()

    assert first[0].hypothesis_id == expected_path_id


@pytest.mark.asyncio
async def test_generate_returns_empty_for_no_supported_checks() -> None:
    asset = ObservedAsset(
        asset_id="unclassified-api",
        kind=AssetKind.API,
        hostname="127.0.0.1",
        port=8080,
        scheme="http",
        observed_at=datetime(
            2026,
            12,
            14,
            12,
            0,
            tzinfo=UTC,
        ),
        allowed_checks=("unknown_check",),
    )

    generator = DeterministicHypothesisGenerator()

    hypotheses = await generator.generate(asset)

    assert hypotheses == ()
