from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Exposure(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str
    cve_id: str = Field(pattern=r"^CVE-\d{4}-\d{4,}$")
    component: str
    version: str
    evidence_id: str  # ID from the trusted inventory/scanner


class PoCCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    cve_id: str
    repository: str
    source_url: str
    source: Literal["github_repository_search"] = "github_repository_search"


class PoCSearchResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    cve_id: str
    candidates: tuple[PoCCandidate, ...]
    complete: bool  # False when the bounded search omitted results


class PoCReviewProposal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    proposal_id: str
    asset_id: str
    cve_id: str
    exposure_evidence_id: str
    candidate: PoCCandidate
    status: Literal["review_required"] = "review_required"


class DiscoveryReview(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    exposure: Exposure
    proposals: tuple[PoCReviewProposal, ...]
    search_complete: bool
    captured_at: datetime
    snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DiscoverySelection(BaseModel):
    """Server-verified link between search and a registered local lab."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str
    cve_id: str
    exposure_evidence_id: str
    proposal_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    repository: str
    lab_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    compose_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
