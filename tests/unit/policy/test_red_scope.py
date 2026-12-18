from datetime import UTC, datetime
from hashlib import sha256

import pytest

from prohori_ai.agents.red.models import (
    AssetKind,
    EvidenceKind,
    EvidenceRecord,
    HypothesisKind,
    ObservedAsset,
    SecurityHypothesis,
    ValidationProposal,
)
from prohori_ai.agents.red.proposals import (
    propose_validation,
)
from prohori_ai.policy.capabilities import (
    CapabilityRegistry,
)
from prohori_ai.policy.models import (
    CapabilityClass,
    ScopePolicy,
    TargetRule,
    TargetRuleKind,
    ToolCapability,
)
from prohori_ai.policy.red_scope import (
    ProposalScopeCode,
    ProposalScopeError,
    check_validation_proposal_scope,
)


@pytest.fixture
def asset() -> ObservedAsset:
    return ObservedAsset(
        asset_id="lab-api",
        kind=AssetKind.API,
        hostname="127.0.0.1",
        port=18080,
        scheme="http",
        observed_at=datetime(
            2026,
            12,
            16,
            12,
            0,
            tzinfo=UTC,
        ),
        allowed_checks=("path_traversal",),
    )


@pytest.fixture
def hypothesis() -> SecurityHypothesis:
    return SecurityHypothesis(
        hypothesis_id="hyp-path",
        asset_id="lab-api",
        kind=HypothesisKind.PATH_TRAVERSAL,
        rationale="Review the bounded file-serving behavior.",
    )


@pytest.fixture
def evidence(
    hypothesis: SecurityHypothesis,
) -> EvidenceRecord:
    summary = "Authorized public file read succeeded."

    return EvidenceRecord(
        evidence_id="evidence-path",
        asset_id=hypothesis.asset_id,
        hypothesis_id=hypothesis.hypothesis_id,
        kind=EvidenceKind.PASSIVE_HTTP_CONTENT,
        source="http://127.0.0.1:18080/files/readme.txt",
        summary=summary,
        collected_at=datetime(
            2026,
            12,
            16,
            12,
            1,
            tzinfo=UTC,
        ),
        collector="bounded_http_reader",
        content_sha256=sha256(
            summary.encode("utf-8"),
        ).hexdigest(),
    )


@pytest.fixture
def proposal(
    hypothesis: SecurityHypothesis,
    evidence: EvidenceRecord,
) -> ValidationProposal:
    result = propose_validation(
        hypothesis,
        (evidence,),
    )

    assert result is not None
    return result


@pytest.fixture
def capabilities() -> CapabilityRegistry:
    return CapabilityRegistry(
        (
            ToolCapability(
                name="active_validation",
                capability_class=CapabilityClass.ACTIVE,
            ),
        )
    )


@pytest.fixture
def scope() -> ScopePolicy:
    return ScopePolicy(
        allowed_targets=(
            TargetRule(
                kind=TargetRuleKind.EXACT_HOST,
                value="127.0.0.1",
            ),
        )
    )


def test_scope_check_binds_trusted_proposal(
    proposal: ValidationProposal,
    asset: ObservedAsset,
    hypothesis: SecurityHypothesis,
    evidence: EvidenceRecord,
    capabilities: CapabilityRegistry,
    scope: ScopePolicy,
) -> None:
    scoped = check_validation_proposal_scope(
        proposal=proposal,
        asset=asset,
        hypothesis=hypothesis,
        evidence=(evidence,),
        scope=scope,
        capabilities=capabilities,
    )

    assert scoped.target == ("http://127.0.0.1:18080")
    assert scoped.allowed_check == "path_traversal"
    assert len(scoped.binding) == 64
    assert scoped.proposal == proposal


def test_scope_check_rejects_disallowed_check(
    proposal: ValidationProposal,
    asset: ObservedAsset,
    hypothesis: SecurityHypothesis,
    evidence: EvidenceRecord,
    capabilities: CapabilityRegistry,
    scope: ScopePolicy,
) -> None:
    disallowed_asset = asset.model_copy(
        update={
            "allowed_checks": (),
        }
    )

    with pytest.raises(
        ProposalScopeError,
    ) as captured:
        check_validation_proposal_scope(
            proposal=proposal,
            asset=disallowed_asset,
            hypothesis=hypothesis,
            evidence=(evidence,),
            scope=scope,
            capabilities=capabilities,
        )

    assert captured.value.code is ProposalScopeCode.CHECK_NOT_ALLOWED


def test_scope_check_rejects_out_of_scope_target(
    proposal: ValidationProposal,
    asset: ObservedAsset,
    hypothesis: SecurityHypothesis,
    evidence: EvidenceRecord,
    capabilities: CapabilityRegistry,
) -> None:
    wrong_scope = ScopePolicy(
        allowed_targets=(
            TargetRule(
                kind=TargetRuleKind.EXACT_HOST,
                value="other.example.internal",
            ),
        )
    )

    with pytest.raises(
        ProposalScopeError,
    ) as captured:
        check_validation_proposal_scope(
            proposal=proposal,
            asset=asset,
            hypothesis=hypothesis,
            evidence=(evidence,),
            scope=wrong_scope,
            capabilities=capabilities,
        )

    assert captured.value.code is ProposalScopeCode.TARGET_OUT_OF_SCOPE


def test_scope_check_rejects_capability_change(
    proposal: ValidationProposal,
    asset: ObservedAsset,
    hypothesis: SecurityHypothesis,
    evidence: EvidenceRecord,
    capabilities: CapabilityRegistry,
    scope: ScopePolicy,
) -> None:
    changed = proposal.model_copy(
        update={
            "requested_capability": "nmap_scan",
        }
    )

    with pytest.raises(
        ProposalScopeError,
    ) as captured:
        check_validation_proposal_scope(
            proposal=changed,
            asset=asset,
            hypothesis=hypothesis,
            evidence=(evidence,),
            scope=scope,
            capabilities=capabilities,
        )

    assert captured.value.code is ProposalScopeCode.CAPABILITY_MISMATCH


def test_scope_check_rejects_changed_evidence(
    proposal: ValidationProposal,
    asset: ObservedAsset,
    hypothesis: SecurityHypothesis,
    evidence: EvidenceRecord,
    capabilities: CapabilityRegistry,
    scope: ScopePolicy,
) -> None:
    changed = evidence.model_copy(
        update={
            "content_sha256": "a" * 64,
        }
    )

    with pytest.raises(
        ProposalScopeError,
    ) as captured:
        check_validation_proposal_scope(
            proposal=proposal,
            asset=asset,
            hypothesis=hypothesis,
            evidence=(changed,),
            scope=scope,
            capabilities=capabilities,
        )

    assert captured.value.code is ProposalScopeCode.EVIDENCE_MISMATCH
