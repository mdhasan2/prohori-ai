"""Trusted scope checking for Red Agent validation proposals."""

import json
from enum import StrEnum
from hashlib import sha256

from pydantic import BaseModel, ConfigDict, Field

from prohori_ai.agents.red.evidence import (
    validate_passive_evidence,
)
from prohori_ai.agents.red.models import (
    EvidenceRecord,
    HypothesisKind,
    ObservedAsset,
    SecurityHypothesis,
    ValidationKind,
    ValidationProposal,
)
from prohori_ai.policy.capabilities import (
    CapabilityRegistry,
)
from prohori_ai.policy.models import (
    CapabilityClass,
    ScopePolicy,
)
from prohori_ai.policy.targeting import (
    target_is_authorized,
)


class ProposalScopeCode(StrEnum):
    ASSET_MISMATCH = "asset_mismatch"
    HYPOTHESIS_MISMATCH = "hypothesis_mismatch"
    EVIDENCE_MISMATCH = "evidence_mismatch"
    VALIDATION_KIND_UNREGISTERED = "validation_kind_unregistered"
    CAPABILITY_MISMATCH = "capability_mismatch"
    CAPABILITY_UNKNOWN = "capability_unknown"
    CAPABILITY_NOT_ACTIVE = "capability_not_active"
    CHECK_NOT_ALLOWED = "check_not_allowed"
    TARGET_OUT_OF_SCOPE = "target_out_of_scope"


class ProposalScopeError(ValueError):
    """Fail-closed error from trusted proposal scope checking."""

    def __init__(
        self,
        code: ProposalScopeCode,
        message: str,
    ) -> None:
        super().__init__(message)
        self.code = code


class ScopedValidationProposal(BaseModel):
    """A proposal bound to one trusted asset and policy target."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    proposal: ValidationProposal
    target: str
    allowed_check: str
    binding: str = Field(
        pattern=r"^[0-9a-f]{64}",
    )
    operation: str


_SCOPE_RULES: dict[
    ValidationKind,
    tuple[
        HypothesisKind,
        str,
        str,
    ],
] = {
    ValidationKind.CHECK_RESPONSE_HEADER: (
        HypothesisKind.MISSING_SECURITY_HEADER,
        "security_headers",
        "active_validation",
    ),
    ValidationKind.CHECK_PATH_TRAVERSAL: (
        HypothesisKind.PATH_TRAVERSAL,
        "path_traversal",
        "active_validation",
    ),
    ValidationKind.CHECK_PHP_UPLOAD_PROGRESS_RCE: (
        HypothesisKind.PHP_UPLOAD_PROGRESS_RCE,
        "php_upload_progress_rce",
        "php_upload_progress_validation",
    ),
}


def check_validation_proposal_scope(
    *,
    proposal: ValidationProposal,
    asset: ObservedAsset,
    hypothesis: SecurityHypothesis,
    evidence: tuple[EvidenceRecord, ...],
    scope: ScopePolicy,
    capabilities: CapabilityRegistry,
) -> ScopedValidationProposal:
    """Bind a Red proposal to trusted scope without authorizing it."""

    if proposal.asset_id != asset.asset_id or hypothesis.asset_id != asset.asset_id:
        raise ProposalScopeError(
            ProposalScopeCode.ASSET_MISMATCH,
            "Proposal, hypothesis, and observed asset do not match",
        )

    if proposal.hypothesis_id != hypothesis.hypothesis_id:
        raise ProposalScopeError(
            ProposalScopeCode.HYPOTHESIS_MISMATCH,
            "Proposal does not reference the supplied hypothesis",
        )

    rule = _SCOPE_RULES.get(
        proposal.validation_kind,
    )

    if rule is None:
        raise ProposalScopeError(
            ProposalScopeCode.VALIDATION_KIND_UNREGISTERED,
            "Validation kind has no trusted scope rule",
        )

    expected_hypothesis_kind, allowed_check, expected_capability = rule

    if hypothesis.kind is not expected_hypothesis_kind:
        raise ProposalScopeError(
            ProposalScopeCode.HYPOTHESIS_MISMATCH,
            "Validation kind does not match the hypothesis kind",
        )

    if proposal.requested_capability != expected_capability:
        raise ProposalScopeError(
            ProposalScopeCode.CAPABILITY_MISMATCH,
            "Proposal requested an unexpected capability",
        )

    if allowed_check not in asset.allowed_checks:
        raise ProposalScopeError(
            ProposalScopeCode.CHECK_NOT_ALLOWED,
            "Validation check is absent from trusted asset context",
        )

    capability = capabilities.get(
        proposal.requested_capability,
    )

    if capability is None:
        raise ProposalScopeError(
            ProposalScopeCode.CAPABILITY_UNKNOWN,
            "Proposal capability is not registered",
        )

    if capability.capability_class is not CapabilityClass.ACTIVE:
        raise ProposalScopeError(
            ProposalScopeCode.CAPABILITY_NOT_ACTIVE,
            "Validation proposals require a registered active capability",
        )

    try:
        bound_evidence = validate_passive_evidence(
            asset_id=asset.asset_id,
            hypothesis=hypothesis,
            evidence=evidence,
        )
    except ValueError as exc:
        raise ProposalScopeError(
            ProposalScopeCode.EVIDENCE_MISMATCH,
            str(exc),
        ) from exc

    expected_ids = tuple(item.evidence_id for item in bound_evidence)
    expected_digests = tuple(
        item.content_sha256 for item in bound_evidence if item.content_sha256 is not None
    )

    if proposal.evidence_ids != expected_ids or proposal.evidence_digests != expected_digests:
        raise ProposalScopeError(
            ProposalScopeCode.EVIDENCE_MISMATCH,
            "Proposal evidence binding does not match trusted evidence",
        )

    target = _asset_target(asset)

    if not target_is_authorized(
        target,
        scope,
    ):
        raise ProposalScopeError(
            ProposalScopeCode.TARGET_OUT_OF_SCOPE,
            "Observed asset target is outside trusted scope",
        )

    operation = (
        f"{proposal.validation_kind.value} against {target} using {proposal.requested_capability}"
    )

    binding = _scope_binding(
        proposal=proposal,
        target=target,
        allowed_check=allowed_check,
    )

    return ScopedValidationProposal(
        proposal=proposal,
        target=target,
        allowed_check=allowed_check,
        binding=binding,
        operation=operation,
    )


def _asset_target(
    asset: ObservedAsset,
) -> str:
    hostname = f"[{asset.hostname}]" if ":" in asset.hostname else asset.hostname

    return f"{asset.scheme}://{hostname}:{asset.port}"


def _scope_binding(
    *,
    proposal: ValidationProposal,
    target: str,
    allowed_check: str,
) -> str:
    payload = {
        "proposal": proposal.model_dump(
            mode="json",
        ),
        "target": target,
        "allowed_check": allowed_check,
    }

    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    )

    return sha256(
        canonical.encode("utf-8"),
    ).hexdigest()
