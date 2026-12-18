"""Supervisor-owned approval enforcement for Red proposals."""

from prohori_ai.agents.red.models import (
    EvidenceRecord,
    ObservedAsset,
    SecurityHypothesis,
    ValidationProposal,
)
from prohori_ai.orchestration.approvals import (
    TrustedApprovalRuntime,
    request_approval,
)
from prohori_ai.orchestration.state import WorkflowState
from prohori_ai.policy.capabilities import (
    CapabilityRegistry,
)
from prohori_ai.policy.models import ScopePolicy
from prohori_ai.policy.red_scope import (
    check_validation_proposal_scope,
)


def request_validation_approval(
    *,
    runtime: TrustedApprovalRuntime,
    state: WorkflowState,
    asset: ObservedAsset,
    scope: ScopePolicy,
    capabilities: CapabilityRegistry,
) -> WorkflowState:
    """Check trusted scope, interrupt, then consult trusted approval."""

    proposal_data = state.get("proposal")
    hypothesis_data = state.get("hypothesis")
    evidence_data = state.get("evidence")

    if proposal_data is None:
        raise ValueError(
            "Workflow state has no validation proposal",
        )

    if hypothesis_data is None:
        raise ValueError(
            "Workflow state has no security hypothesis",
        )

    if evidence_data is None:
        raise ValueError(
            "Workflow state has no passive evidence",
        )

    proposal = ValidationProposal.model_validate(
        proposal_data,
    )
    hypothesis = SecurityHypothesis.model_validate(
        hypothesis_data,
    )
    evidence = tuple(EvidenceRecord.model_validate(item) for item in evidence_data)

    scoped = check_validation_proposal_scope(
        proposal=proposal,
        asset=asset,
        hypothesis=hypothesis,
        evidence=evidence,
        scope=scope,
        capabilities=capabilities,
    )

    return request_approval(
        runtime=runtime,
        state=state,
        gate="validation",
        binding=scoped.binding,
        asset_id=asset.asset_id,
        operation=scoped.operation,
    )
