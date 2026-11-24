"""Readiness contract for the planned local PHP demonstration."""

from typing import Literal

from pydantic import Field

from prohori_ai.domain.common import DomainModel


class PhpDemoReadiness(DomainModel):
    """Describe integration availability without authorizing execution."""

    scenario_id: Literal["php2shell-lab"] = "php2shell-lab"
    asset_id: Literal["demo-php-app"] = "demo-php-app"
    readiness: Literal["not_configured"] = "not_configured"
    execution_enabled: Literal[False] = False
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
