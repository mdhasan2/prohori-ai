"""Read-only metadata for the planned PHP demonstration."""

from prohori_ai.domain.php_demo import PhpDemoReadiness

POC_REVISION = "df8b16fe69ab7218f496b5d88127253fc90ff92e"


def get_php_demo_readiness() -> PhpDemoReadiness:
    """Report this build's integration status without contacting a target."""
    return PhpDemoReadiness(poc_revision=POC_REVISION)
