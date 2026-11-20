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
