from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AssetKind(StrEnum):
    WEB_SERVICE = "web_service"
    API = "api"
    CONTAINER = "container"


class ObservedAsset(BaseModel):
    """An asset returned by the trusted Asset Context boundary."""

    model_config = ConfigDict(frozen=True)

    asset_id: str
    kind: AssetKind
    hostname: str
    port: int = Field(ge=1, le=65535)
    scheme: str
    observed_at: datetime

    # These checks come from trusted asset configuration. They identify
    # hypotheses the Red Agent may form; they do not authorize execution.
    allowed_checks: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Hypotheses
# ---------------------------------------------------------------------------


class HypothesisKind(StrEnum):
    MISSING_SECURITY_HEADER = "missing_security_header"
    EXPOSED_DEBUG_METADATA = "exposed_debug_metadata"
    PATH_TRAVERSAL = "path_traversal"
    PHP_UPLOAD_PROGRESS_RCE = "php_upload_progress_rce"


class HypothesisStatus(StrEnum):
    PROPOSED = "proposed"
    SUPPORTED = "supported"
    REJECTED = "rejected"
    INCONCLUSIVE = "inconclusive"


class SecurityHypothesis(BaseModel):
    model_config = ConfigDict(frozen=True)

    hypothesis_id: str
    asset_id: str
    kind: HypothesisKind
    rationale: str = Field(min_length=1, max_length=500)
    status: HypothesisStatus = HypothesisStatus.PROPOSED


class EvidenceKind(StrEnum):
    PASSIVE_HTTP_METADATA = "passive_http_metadata"
    PASSIVE_HTTP_CONTENT = "passive_http_content"
    ACTIVE_VALIDATION = "active_validation"


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    evidence_id: str
    asset_id: str
    hypothesis_id: str
    kind: EvidenceKind
    source: str
    summary: str
    collected_at: datetime

    # Existing scenario-specific evidence remains compatible. The reusable
    # passive-evidence boundary requires these fields before proposing.
    collector: str = Field(
        default="unspecified",
        min_length=1,
        max_length=120,
    )
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class ValidationKind(StrEnum):
    CHECK_RESPONSE_HEADER = "check_response_header"
    CHECK_PATH_TRAVERSAL = "check_path_traversal"
    CHECK_PHP_UPLOAD_PROGRESS_RCE = "check_php_upload_progress_rce"


class ValidationProposal(BaseModel):
    model_config = ConfigDict(frozen=True)

    proposal_id: str
    asset_id: str
    hypothesis_id: str
    validation_kind: ValidationKind

    requested_capability: str
    rationale: str = Field(
        min_length=1,
        max_length=500,
    )

    evidence_ids: tuple[str, ...]
    evidence_digests: tuple[str, ...] = ()


class PhpValidationProposal(ValidationProposal):
    """Bind approval to the exact local PoC action."""

    target_url: str
    poc_revision: str
    poc_sha256: str
    command: str
    retries: int


class BookwormValidationProposal(PhpValidationProposal):
    """Bind approval to the fixed Bookwom invocation."""

    profile: Literal["bookworm"] = "bookworm"
    timeout_seconds: Literal[20] = 20
    auto_offsets: Literal[False] = False
    offsets_file: Literal[""] = ""


class RedFindingStatus(StrEnum):
    CONFIRMED = "confirmed"
    NOT_CONFIRMED = "not_confirmed"


class FindingSeverity(StrEnum):
    INFORMATIONAL = "informational"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ValidationResult(BaseModel):
    """Result returned by a bounded validation executor."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    proposal_id: str
    asset_id: str
    hypothesis_id: str
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")

    confirmed: bool
    summary: str = Field(min_length=1, max_length=4_000)
    evidence: EvidenceRecord
    completed_at: datetime


class StructuredFinding(BaseModel):
    """Finding bound to proposal, approval scope, and validation evidence."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    finding_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    asset_id: str
    hypothesis_id: str
    proposal_id: str
    validation_kind: ValidationKind

    status: RedFindingStatus
    severity: FindingSeverity
    title: str = Field(min_length=1, max_length=300)
    summary: str = Field(min_length=1, max_length=4_000)

    approval_binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_ids: tuple[str, ...]
    evidence_digests: tuple[str, ...]
    created_at: datetime
