"""Read-only metadata for the planned PHP demonstration."""

from http.client import HTTPException

from prohori_ai.domain.php_demo import (
    PhpDemoReadiness,
    PhpLabAvailable,
    PhpLabHealth,
    PhpLabUnavailable,
)
from prohori_ai.infrastructure.php_lab_health import read_php_lab_observation

POC_REVISION = "df8b16fe69ab7218f496b5d88127253fc90ff92e"


def get_php_demo_readiness() -> PhpDemoReadiness:
    """Report this build's integration status without contacting a target."""
    return PhpDemoReadiness(poc_revision=POC_REVISION)


def get_php_lab_health() -> PhpLabHealth:
    """Observe fixture health without changing readiness or inventory."""
    try:
        observation = read_php_lab_observation()
    except TimeoutError:
        return PhpLabUnavailable(reason="timeout")
    except OSError:
        return PhpLabUnavailable(reason="unreachable")
    except (HTTPException, ValueError):
        return PhpLabUnavailable(reason="invalid_response")

    return PhpLabAvailable(observation=observation)
