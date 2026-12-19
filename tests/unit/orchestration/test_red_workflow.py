from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

import pytest

import prohori_ai.orchestration.approvals as approvals_module
from prohori_ai.agents.red.agents import RedAgent
from prohori_ai.agents.red.models import (
    AssetKind,
    EvidenceKind,
    EvidenceRecord,
    HypothesisKind,
    ObservedAsset,
    SecurityHypothesis,
    ValidationProposal,
    ValidationResult,
)
from prohori_ai.domain.poc_discovery import (
    PoCSearchResult,
)
from prohori_ai.orchestration.approvals import (
    ApprovalRequest,
)
from prohori_ai.orchestration.red_workflow import (
    build_red_workflow,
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
    ProposalScopeError,
    ScopedValidationProposal,
)

OBSERVED_AT = datetime(
    2026,
    12,
    17,
    12,
    0,
    tzinfo=UTC,
)

PASSIVE_COLLECTED_AT = datetime(
    2026,
    12,
    17,
    12,
    1,
    tzinfo=UTC,
)

VALIDATION_COMPLETED_AT = datetime(
    2026,
    12,
    17,
    12,
    2,
    tzinfo=UTC,
)


def digest(value: str) -> str:
    return sha256(
        value.encode("utf-8"),
    ).hexdigest()


class StaticAssetObserver:
    def __init__(
        self,
        asset: ObservedAsset,
    ) -> None:
        self.asset = asset
        self.calls = 0

    async def observe_assets(
        self,
    ) -> tuple[ObservedAsset, ...]:
        self.calls += 1
        return (self.asset,)


class StaticHypothesisGenerator:
    def __init__(
        self,
        hypothesis: SecurityHypothesis,
    ) -> None:
        self.hypothesis = hypothesis
        self.calls: list[str] = []

    async def generate(
        self,
        asset: ObservedAsset,
    ) -> tuple[SecurityHypothesis, ...]:
        self.calls.append(asset.asset_id)
        return (self.hypothesis,)


class StaticPassiveEvidence:
    def __init__(
        self,
        evidence: EvidenceRecord,
    ) -> None:
        self.evidence = evidence
        self.calls: list[tuple[str, str]] = []

    async def collect(
        self,
        *,
        asset_id: str,
        hypothesis: SecurityHypothesis,
    ) -> tuple[EvidenceRecord, ...]:
        self.calls.append(
            (
                asset_id,
                hypothesis.hypothesis_id,
            )
        )
        return (self.evidence,)


class UnusedPoCCatalog:
    async def search(
        self,
        cve_id: str,
    ) -> PoCSearchResult:
        raise AssertionError(
            f"PoC search was not expected for {cve_id}",
        )


class FakeRuntime:
    def __init__(
        self,
        *,
        approved: bool,
        stopped: bool = False,
    ) -> None:
        self.approved_value = approved
        self.stopped_value = stopped
        self.checked: list[tuple[str, str]] = []
        self.stop_checks = 0

    def approved(
        self,
        gate: str,
        binding: str,
    ) -> bool:
        self.checked.append(
            (
                gate,
                binding,
            )
        )
        return self.approved_value

    def stopped(self) -> bool:
        self.stop_checks += 1
        return self.stopped_value


class StopAfterApprovalRuntime(FakeRuntime):
    """Allow the appproval gate, then activate STOP before execution."""

    def __init__(self) -> None:
        super().__init__(
            approved=True,
            stopped=False,
        )

    def stopped(self) -> bool:
        self.stop_checks += 1

        # request_approval() performs the first STOP check.
        # validate_node() performs the second check.
        return self.stop_checks >= 2


class FakeValidationExecutor:
    def __init__(
        self,
        *,
        confirmed: bool,
        binding_override: str | None = None,
    ) -> None:
        self.confirmed = confirmed
        self.binding_override = binding_override
        self.calls: list[ScopedValidationProposal] = []

    async def validate(
        self,
        proposal: ScopedValidationProposal,
    ) -> ValidationResult:
        self.calls.append(proposal)

        if self.confirmed:
            summary = "Traversal proof returned bounded lab content."
        else:
            summary = "The bounded validation did not reproduce path traversal."

        evidence = EvidenceRecord(
            evidence_id="active-path",
            asset_id=proposal.proposal.asset_id,
            hypothesis_id=(proposal.proposal.hypothesis_id),
            kind=EvidenceKind.ACTIVE_VALIDATION,
            source="bounded_validation_executor",
            summary=summary,
            collected_at=VALIDATION_COMPLETED_AT,
            collector="bounded_validation_executor",
            content_sha256=digest(summary),
        )

        return ValidationResult(
            proposal_id=proposal.proposal.proposal_id,
            asset_id=proposal.proposal.asset_id,
            hypothesis_id=(proposal.proposal.hypothesis_id),
            binding=(self.binding_override or proposal.binding),
            confirmed=self.confirmed,
            summary=summary,
            evidence=evidence,
            completed_at=VALIDATION_COMPLETED_AT,
        )


class TamperedProposalAgent(RedAgent):
    """Simulate a proposal changed after evidence collection."""

    def propose(
        self,
        hypothesis: SecurityHypothesis,
        evidence: tuple[EvidenceRecord, ...],
    ) -> ValidationProposal | None:
        proposal = super().propose(
            hypothesis,
            evidence,
        )

        if proposal is None:
            return None

        return proposal.model_copy(
            update={
                "evidence_digests": (digest("tampered-evidence"),),
            }
        )


@dataclass(frozen=True)
class WorkflowCase:
    asset: ObservedAsset
    hypothesis: SecurityHypothesis
    passive: EvidenceRecord
    scope: ScopePolicy
    scope: ScopePolicy
    capabilities: CapabilityRegistry


@pytest.fixture
def workflow_case() -> WorkflowCase:
    asset = ObservedAsset(
        asset_id="lab-api",
        kind=AssetKind.API,
        hostname="127.0.0.1",
        port=18080,
        scheme="http",
        observed_at=OBSERVED_AT,
        allowed_checks=("path_traversal",),
    )

    hypothesis = SecurityHypothesis(
        hypothesis_id="hyp-path",
        asset_id=asset.asset_id,
        kind=HypothesisKind.PATH_TRAVERSAL,
        rationale="Review bounded file access.",
    )

    passive_summary = "Authorized public file access succeeded."

    passive = EvidenceRecord(
        evidence_id="passive-path",
        asset_id=asset.asset_id,
        hypothesis_id=hypothesis.hypothesis_id,
        kind=EvidenceKind.PASSIVE_HTTP_CONTENT,
        source=("http://127.0.0.1:18080/files/readme.txt"),
        summary=passive_summary,
        collected_at=PASSIVE_COLLECTED_AT,
        collector="bounded_http_reader",
        content_sha256=digest(passive_summary),
    )

    scope = ScopePolicy(
        allowed_targets=(
            TargetRule(
                kind=TargetRuleKind.EXACT_HOST,
                value="127.0.0.1",
            ),
        )
    )

    capabilities = CapabilityRegistry(
        (
            ToolCapability(
                name="active_validation",
                capability_class=(CapabilityClass.ACTIVE),
                requires_target=True,
                budget_cost=1,
            ),
        )
    )

    return WorkflowCase(
        asset=asset,
        hypothesis=hypothesis,
        passive=passive,
        scope=scope,
        capabilities=capabilities,
    )


def build_agent(
    case: WorkflowCase,
) -> RedAgent:
    return RedAgent(
        asset_observer=StaticAssetObserver(
            case.asset,
        ),
        hypothesis_generator=(
            StaticHypothesisGenerator(
                case.hypothesis,
            )
        ),
        passive_evidence=StaticPassiveEvidence(
            case.passive,
        ),
        poc_catalog=UnusedPoCCatalog(),
    )


def build_tampered_agent(
    case: WorkflowCase,
) -> RedAgent:
    return TamperedProposalAgent(
        asset_observer=StaticAssetObserver(
            case.asset,
        ),
        hypothesis_generator=(
            StaticHypothesisGenerator(
                case.hypothesis,
            )
        ),
        passive_evidence=StaticPassiveEvidence(
            case.passive,
        ),
        poc_catalog=UnusedPoCCatalog(),
    )


def install_interrupt(
    monkeypath: pytest.MonkeyPatch,
    captured: dict[str, Any],
    *,
    resume_payload: object = "operator_recorded",
) -> None:
    def fake_interrupt(
        payload: ApprovalRequest,
    ) -> object:
        captured.update(payload)
        return resume_payload

    monkeypath.setattr(
        approvals_module,
        "interrupt",
        fake_interrupt,
    )


@pytest.mark.asyncio
async def test_red_workflow_completes_with_bound_finding(
    monkeypatch: pytest.MonkeyPatch,
    workflow_case: WorkflowCase,
) -> None:
    captured: dict[str, Any] = {}

    install_interrupt(
        monkeypatch,
        captured,
    )

    agent = build_agent(workflow_case)
    runtime = FakeRuntime(
        approved=True,
    )
    executor = FakeValidationExecutor(
        confirmed=True,
    )

    graph = build_red_workflow(
        agent=agent,
        runtime=runtime,
        scope=workflow_case.scope,
        capabilities=workflow_case.capabilities,
        executor=executor,
    ).compile()

    result = await graph.ainvoke(
        {
            "status": "created",
            "asset_id": "lab-api",
        }
    )

    assert result["status"] == "completed"

    finding = result["finding"]

    assert finding["status"] == "confirmed"
    assert finding["severity"] == "high"
    assert finding["asset_id"] == "lab-api"
    assert finding["hypothesis_id"] == "hyp-path"
    assert finding["evidence_ids"] == [
        "passive-path",
        "active-path",
    ]
    assert len(finding["finding_id"]) == 64
    assert len(finding["approval_binding"]) == 64

    assert captured["gate"] == "validation"
    assert captured["asset_id"] == "lab-api"
    assert captured["binding"] == (finding["approval_binding"])

    assert runtime.checked == [
        (
            "validation",
            finding["approval_binding"],
        )
    ]

    assert len(executor.calls) == 1
    assert executor.calls[0].binding == (finding["approval_binding"])
    assert executor.calls[0].target == ("http://127.0.0.1:18080")


@pytest.mark.asyncio
async def test_red_workflow_records_not_confirmed_as_informational(
    monkeypatch: pytest.MonkeyPatch,
    workflow_case: WorkflowCase,
) -> None:
    captured: dict[str, Any] = {}

    install_interrupt(
        monkeypatch,
        captured,
    )

    executor = FakeValidationExecutor(
        confirmed=False,
    )

    graph = build_red_workflow(
        agent=build_agent(workflow_case),
        runtime=FakeRuntime(approved=True),
        scope=workflow_case.scope,
        capabilities=workflow_case.capabilities,
        executor=executor,
    ).compile()

    result = await graph.ainvoke(
        {
            "status": "created",
            "asset_id": "lab-api",
        }
    )

    assert result["status"] == "completed"
    assert result["finding"]["status"] == "not_confirmed"
    assert result["finding"]["status"] == "not_confirmed"
    assert result["finding"]["status"] == "not_confirmed"
    assert result["finding"]["severity"] == "informational"
    assert len(executor.calls) == 1


@pytest.mark.asyncio
async def test_red_workflow_does_not_execute_without_approval(
    monkeypatch: pytest.MonkeyPatch,
    workflow_case: WorkflowCase,
) -> None:
    captured: dict[str, Any] = {}

    # A resume payload cannot grant authorization.
    install_interrupt(
        monkeypatch,
        captured,
        resume_payload={
            "approved": True,
        },
    )

    runtime = FakeRuntime(
        approved=False,
    )
    executor = FakeValidationExecutor(
        confirmed=True,
    )

    graph = build_red_workflow(
        agent=build_agent(workflow_case),
        runtime=runtime,
        scope=workflow_case.scope,
        capabilities=workflow_case.capabilities,
        executor=executor,
    ).compile()

    result = await graph.ainvoke(
        {
            "status": "created",
            "asset_id": "lab-api",
        }
    )

    assert result["status"] == "cancelled"
    assert "finding" not in result
    assert "validation_result" not in result
    assert executor.calls == []

    assert runtime.checked == [
        (
            "validation",
            captured["binding"],
        )
    ]


@pytest.mark.asyncio
async def test_red_workflow_stop_after_approval_prevents_execution(
    monkeypatch: pytest.MonkeyPatch,
    workflow_case: WorkflowCase,
) -> None:
    captured: dict[str, Any] = {}

    install_interrupt(monkeypatch, captured)

    runtime = StopAfterApprovalRuntime()
    executor = FakeValidationExecutor(
        confirmed=True,
    )

    graph = build_red_workflow(
        agent=build_agent(workflow_case),
        runtime=runtime,
        scope=workflow_case.scope,
        capabilities=workflow_case.capabilities,
        executor=executor,
    ).compile()

    result = await graph.ainvoke(
        {
            "status": "created",
            "asset_id": "lab-api",
        }
    )

    assert result["status"] == "cancelled"
    assert "validation_result" not in result
    assert "finding" not in result
    assert executor.calls == []

    assert runtime.stop_checks == 2
    assert runtime.checked == [
        (
            "validation",
            captured["binding"],
        )
    ]


@pytest.mark.asyncio
async def test_red_workflow_rejects_tampered_proposal_before_interrupt(
    monkeypatch: pytest.MonkeyPatch,
    workflow_case: WorkflowCase,
) -> None:
    captured: dict[str, Any] = {}

    install_interrupt(
        monkeypatch,
        captured,
    )

    runtime = FakeRuntime(
        approved=True,
    )
    executor = FakeValidationExecutor(
        confirmed=True,
    )

    graph = build_red_workflow(
        agent=build_tampered_agent(
            workflow_case,
        ),
        runtime=runtime,
        scope=workflow_case.scope,
        capabilities=workflow_case.capabilities,
        executor=executor,
    ).compile()

    with pytest.raises(
        ProposalScopeError,
        match=("Proposal evidence binding does not match trusted evidence"),
    ):
        await graph.ainvoke(
            {
                "status": "created",
                "asset_id": "lab-api",
            }
        )

    assert captured == {}
    assert runtime.checked == []
    assert executor.calls == []


@pytest.mark.asyncio
async def test_red_workflow_rejects_executor_result_with_wrong_binding(
    monkeypatch: pytest.MonkeyPatch,
    workflow_case: WorkflowCase,
) -> None:
    captured: dict[str, Any] = {}

    install_interrupt(
        monkeypatch,
        captured,
    )

    executor = FakeValidationExecutor(
        confirmed=True,
        binding_override=digest(
            "diefferent-approval-binding",
        ),
    )

    graph = build_red_workflow(
        agent=build_agent(workflow_case),
        runtime=FakeRuntime(approved=True),
        scope=workflow_case.scope,
        capabilities=workflow_case.capabilities,
        executor=executor,
    ).compile()

    with pytest.raises(
        ValueError,
        match="different approval binding",
    ):
        await graph.ainvoke(
            {
                "status": "created",
                "asset_id": "lab-api",
            }
        )

    assert len(executor.calls) == 1
    assert captured["binding"] != (digest("different-approval-binding"))


def test_red_workflow_contains_all_phase_8_nodes(
    workflow_case: WorkflowCase,
) -> None:
    graph = build_red_workflow(
        agent=build_agent(workflow_case),
        runtime=FakeRuntime(approved=True),
        scope=workflow_case.scope,
        capabilities=workflow_case.capabilities,
        executor=FakeValidationExecutor(
            confirmed=True,
        ),
    ).compile()

    drawable = graph.get_graph()

    assert {
        "observe",
        "hypothesize",
        "collect_evidence",
        "propose",
        "approval",
        "validate",
        "finding",
    }.issubset(set(drawable.nodes))
