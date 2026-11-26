"""Read-only metadata for the planned PHP demonstration."""

from http.client import HTTPException

from prohori_ai.domain.php_demo import (
    PhpBookwormAvailable,
    PhpBookwormStatus,
    PhpBookWormUnavailable,
    PhpDemoReadiness,
    PhpLabAvailable,
    PhpLabHealth,
    PhpLabUnavailable,
    PhpPocCompatibility,
)
from prohori_ai.infrastructure.php_bookworm_health import read_php_bookworm_observation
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


def get_php_poc_compatibility() -> PhpPocCompatibility:
    """Report the reviewed manifest's mismatch with the pinned profile."""
    return PhpPocCompatibility(observed_architecture="linux/amd64")


def get_php_bookworm_status() -> PhpBookwormStatus:
    try:
        observation = read_php_bookworm_observation()
    except TimeoutError:
        return PhpBookWormUnavailable(reason="timeout")
    except OSError:
        return PhpBookWormUnavailable(reason="unreachable")
    except (HTTPException, ValueError):
        return PhpBookWormUnavailable(reason="invalid_response")

    runtime_requirements_match = (
        observation.php_version == "8.4.26"
        and observation.sapi == "apache2handler"
        and observation.architecture == "x86_64"
        and observation.distribution_id == "debian"
        and observation.distribution_version == "12"
        and observation.apache_version.startswith("Apache/2.4.")
        and observation.prefork_loaded
        and observation.memory_limit == "8M"
        and observation.max_input_vars == "1000"
        and observation.session_upload_progress_enabled
    )

    return PhpBookwormAvailable(
        profile_match=runtime_requirements_match,
        observation=observation,
    )
