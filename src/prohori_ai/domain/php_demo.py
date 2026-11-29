"""Readiness contract for the planned local PHP demonstration."""

from typing import Literal

from pydantic import Field

from prohori_ai.domain.common import DomainModel


class PhpDemoReadiness(DomainModel):
    """Describe integration availability without authorizing execution."""

    scenario_id: Literal["php2shell-lab"] = "php2shell-lab"
    asset_id: Literal["demo-php-app"] = "demo-php-app"
    readiness: Literal["not_configured", "configured"] = "not_configured"
    execution_enabled: bool = False
    poc_revision: str = Field(pattern=r"^[0-9a-f]{40}$")


class PhpLabObservation(DomainModel):
    """Runtime information reported by the fixed health fixture."""

    fixture_id: Literal["prohori-php-health"]
    php_version: str = Field(
        min_length=5,
        max_length=40,
        pattern=r"^[0-9]+\.[0-9]+\.[0-9]+[A-Za-z0-9.+~-]*$",
    )
    sapi: Literal["cli-server"]
    architecture: str = Field(
        min_length=1,
        max_length=32,
        pattern=r"^[A-Za-z0-9_-]+$",
    )


class PhpLabAvailable(DomainModel):
    """A successful health observation, not vulnerability evidence."""

    status: Literal["available"] = "available"
    observation: PhpLabObservation


class PhpLabUnavailable(DomainModel):
    """A health attempt that could not produce a valid observation."""

    status: Literal["unavailable"] = "unavailable"
    reason: Literal["unreachable", "timeout", "invalid_response"]


PhpLabHealth = PhpLabAvailable | PhpLabUnavailable


class PhpPocCompatibility(DomainModel):
    """Compare a recorded image manifest with the pinned PoC profile."""

    profile: Literal["bookworm"] = "bookworm"
    expected_architecture: Literal["linux/amd64"] = "linux/amd64"
    expected_distribution: Literal["debian:bookworm-slim"] = "debian:bookworm-slim"
    observed_architecture: Literal["linux/amd64"]
    observed_distribution: Literal["debian:trixie-slim"] = "debian:trixie-slim"
    observed_manifest_digest: Literal[
        "sha256:b0ae0e0d4a3b7f0e800017482752b94f58ab049f2d7fcd108e5452afce3f50d1"
    ] = "sha256:b0ae0e0d4a3b7f0e800017482752b94f58ab049f2d7fcd108e5452afce3f50d1"
    status: Literal["mismatch"] = "mismatch"
    reason: Literal["base_distribution_differs"] = "base_distribution_differs"
    execution_enabled: Literal[False] = False


class PhpBookwormObservation(DomainModel):
    fixture_id: Literal["prohori-php-bookworm"]
    php_version: str
    sapi: str
    architecture: str
    distribution_id: str
    distribution_version: str
    apache_version: str
    prefork_loaded: bool
    memory_limit: str
    max_input_vars: str
    session_upload_progress_enabled: bool


class PhpBookwormAvailable(DomainModel):
    status: Literal["available"] = "available"
    profile_match: bool
    observation: PhpBookwormObservation


class PhpBookWormUnavailable(DomainModel):
    status: Literal["unavailable"] = "unavailable"
    reason: Literal["unreachable", "timeout", "invalid_response"]


PhpBookwormStatus = PhpBookwormAvailable | PhpBookWormUnavailable


class PhpValidationResult(DomainModel):
    status: Literal["success", "failed", "unavailable"]
    reason: str
    proof: str | None = None


class PhpCozybearReadiness(DomainModel):
    cve_id: Literal["CVE-2026-109618"] = "CVE-2026-109618"
    poc_id: Literal["cozybear"] = "cozybear"
    poc_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    readiness: Literal["configured", "not_configured"]
    execution_enabled: bool


class PhpCozybearTargetAvailable(DomainModel):
    status: Literal["available"] = "available"


class PhpCozybearTargetUnavailable(DomainModel):
    status: Literal["unavailable"] = "unavailable"
    reason: Literal["unavailable", "timeout", "invalid_response"]


PhpCozybearTargetStatus = PhpCozybearTargetAvailable | PhpCozybearTargetUnavailable
