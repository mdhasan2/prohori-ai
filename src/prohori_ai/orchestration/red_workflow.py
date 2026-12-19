"""Reusable Red Agent workflow with Supervisor-owned authorization."""

from typing import Protocol

from langgraph.graph import END, START, StateGraph

from prohori_ai.agents.red.agents import RedAgent
from prohori_ai.agents.red.models import (
    EvidenceRecord,
    ObservedAsset,
    SecurityHypothesis,
    ValidationProposal,
    ValidationResult,
)
from prohori_ai.orchestration.approvals import (
    TrustedApprovalRuntime,
)
from prohori_ai.orchestration.red_approvals import (
    request_validation_approval,
)
from prohori_ai.orchestration.state import WorkflowState
from prohori_ai.policy.capabilities import (
    CapabilityRegistry,
)
from prohori_ai.policy.models import ScopePolicy
from prohori_ai.policy.red_scope import (
    ScopedValidationProposal,
    check_validation_proposal_scope,
)


class ValidationExecutorPort(Protocol):
    """Execute only a proposal already bound by trusted policy."""

    async def validate(
        self,
        proposal: ScopedValidationProposal,
    ) -> ValidationResult: ...


def build_red_workflow(
    *,
    agent: RedAgent,
    runtime: TrustedApprovalRuntime,
    scope: ScopePolicy,
    capabilities: CapabilityRegistry,
    executor: ValidationExecutorPort,
) -> StateGraph[
    WorkflowState,
    None,
    WorkflowState,
    WorkflowState,
]:
    """Build one bounded asset/hypothesis Red workflow."""

    async def observe_node(
        state: WorkflowState,
    ) -> WorkflowState:
        requested_asset_id = state.get("asset_id")

        if not requested_asset_id:
            raise ValueError(
                "Red workflow requires an asset_id",
            )

        assets = await agent.observe()
        matches = tuple(asset for asset in assets if asset.asset_id == requested_asset_id)

        if len(matches) != 1:
            raise ValueError(
                "Trusted asset context must return exactly one requested asset",
            )

        return {
            "status": "observed",
            "asset": matches[0].model_dump(mode="json"),
        }

    async def hypothesize_node(
        state: WorkflowState,
    ) -> WorkflowState:
        asset_data = state.get("asset")

        if asset_data is None:
            raise ValueError(
                "Hypothesis generation requires an observed asset",
            )

        asset = ObservedAsset.model_validate(asset_data)
        hypotheses = await agent.hypothesize(asset)

        # Phase 8 executes one bounded hypothesis per graph run.
        if len(hypotheses) != 1:
            raise ValueError(
                "Red workflow requires exactly one hypothesis per run",
            )

        return {
            "status": "hypothesized",
            "hypothesis": hypotheses[0].model_dump(
                mode="json",
            ),
        }

    async def evidence_node(
        state: WorkflowState,
    ) -> WorkflowState:
        hypothesis_data = state.get("hypothesis")

        if hypothesis_data is None:
            raise ValueError(
                "Evidence collection requires a hypothesis",
            )

        hypothesis = SecurityHypothesis.model_validate(
            hypothesis_data,
        )
        evidence = await agent.collect_evidence(
            hypothesis,
        )

        return {
            "status": "evidence_collected",
            "evidence": [item.model_dump(mode="json") for item in evidence],
        }

    def proposal_node(
        state: WorkflowState,
    ) -> WorkflowState:
        hypothesis_data = state.get("hypothesis")
        evidence_data = state.get("evidence")

        if hypothesis_data is None or evidence_data is None:
            raise ValueError(
                "Proposal requires hypothesis and evidence",
            )

        hypothesis = SecurityHypothesis.model_validate(
            hypothesis_data,
        )
        evidence = tuple(EvidenceRecord.model_validate(item) for item in evidence_data)

        proposal = agent.propose(
            hypothesis,
            evidence,
        )

        if proposal is None:
            raise ValueError(
                "Evidence did not produce a validation proposal",
            )

        return {"status": "proposed", "proposal": proposal.model_dump(mode="json")}

    def approval_node(
        state: WorkflowState,
    ) -> WorkflowState:
        asset_data = state.get("asset")

        if asset_data is None:
            raise ValueError(
                "Approval requires an observed asset",
            )

        return request_validation_approval(
            runtime=runtime,
            state=state,
            asset=ObservedAsset.model_validate(asset_data),
            scope=scope,
            capabilities=capabilities,
        )

    def route_after_approval(
        state: WorkflowState,
    ) -> str:
        if state.get("status") == "approved":
            return "validate"

        return END

    def route_after_validation(
        state: WorkflowState,
    ) -> str:
        """Create only after validation produced a result."""

        if state.get("status") == "validated":
            return "finding"

        return END

    async def validate_node(
        state: WorkflowState,
    ) -> WorkflowState:
        if runtime.stopped():
            return {
                "status": "cancelled",
            }

        asset = ObservedAsset.model_validate(
            state["asset"],
        )
        hypothesis = SecurityHypothesis.model_validate(
            state["hypothesis"],
        )
        proposal = ValidationProposal.model_validate(
            state["proposal"],
        )
        evidence = tuple(EvidenceRecord.model_validate(item) for item in state["evidence"])

        # Revalidate immediately before execution. The approval interrupt
        # does not make the checkpointed proposal permanently trustworthy.
        scoped = check_validation_proposal_scope(
            proposal=proposal,
            asset=asset,
            hypothesis=hypothesis,
            evidence=evidence,
            scope=scope,
            capabilities=capabilities,
        )

        result = await executor.validate(scoped)

        return {
            "status": "validated",
            "validation_result": result.model_dump(
                mode="json",
            ),
        }

    def finding_node(
        state: WorkflowState,
    ) -> WorkflowState:
        hypothesis = SecurityHypothesis.model_validate(
            state["hypothesis"],
        )
        proposal = ValidationProposal.model_validate(
            state["proposal"],
        )
        evidence = tuple(EvidenceRecord.model_validate(item) for item in state["evidence"])
        result = ValidationResult.model_validate(
            state["validation_result"],
        )

        scoped = check_validation_proposal_scope(
            proposal=proposal,
            asset=ObservedAsset.model_validate(
                state["asset"],
            ),
            hypothesis=hypothesis,
            evidence=evidence,
            scope=scope,
            capabilities=capabilities,
        )

        finding = agent.interpret_result(
            hypothesis=hypothesis,
            proposal=proposal,
            passive_evidence=evidence,
            expected_binding=scoped.binding,
            result=result,
        )

        return {
            "status": "completed",
            "finding": finding.model_dump(mode="json"),
        }

    builder = StateGraph(WorkflowState)

    builder.add_node("observe", observe_node)
    builder.add_node("hypothesize", hypothesize_node)
    builder.add_node("collect_evidence", evidence_node)
    builder.add_node("propose", proposal_node)
    builder.add_node("approval", approval_node)
    builder.add_node("validate", validate_node)
    builder.add_node("finding", finding_node)

    builder.add_edge(START, "observe")
    builder.add_edge("observe", "hypothesize")
    builder.add_edge("hypothesize", "collect_evidence")
    builder.add_edge("collect_evidence", "propose")
    builder.add_edge("propose", "approval")

    builder.add_conditional_edges(
        "approval",
        route_after_approval,
        {
            "validate": "validate",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "validate",
        route_after_validation,
        {
            "finding": "finding",
            END: END,
        },
    )
    builder.add_edge("finding", END)

    return builder
