from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

import pytest

import prohori_ai.orchestration.approvals as approvals_module
from prohori_ai.agents.red.models import (
    AssetKind,
    EvidenceKind,
    EvidenceRecord,
    HypothesisKind,
    ObservedAsset,
    SecurityHypothesis,
)
from prohori_ai.agents.red.proposals import (
    propose_validation,
)
from prohori_ai.orchestration.approvals import ApprovalRequest
from prohori_ai.orchestration.red_approvals import (
    request_validation_approval,
)
from prohori_ai.orchestration.state import WorkflowState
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
from prohori_ai.policy.red_scope import ProposalScopeError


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
        return self.stopped_value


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
def state() -> WorkflowState:
    hypothesis = SecurityHypothesis(
        hypothesis_id="hyp-path",
        asset_id="lab-api",
        kind=HypothesisKind.PATH_TRAVERSAL,
        rationale="Review bounded file-serving behavior.",
    )

    summary = "Authorized public file read succeeded."

    evidence = EvidenceRecord(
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

    proposal = propose_validation(
        hypothesis,
        (evidence,),
    )

    assert proposal is not None

    return {
        "status": "proposed",
        "hypothesis": hypothesis.model_dump(
            mode="json",
        ),
        "evidence": [
            evidence.model_dump(
                mode="json",
            )
        ],
        "proposal": proposal.model_dump(
            mode="json",
        ),
    }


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


def install_interrupt(
    monkeypatch: pytest.MonkeyPatch,
    captured: dict[str, Any],
    resume_payload: object = "operator_recorded",
) -> None:
    def fake_interrupt(
        payload: ApprovalRequest,
    ) -> object:
        captured.update(payload)
        return resume_payload

    monkeypatch.setattr(
        approvals_module,
        "interrupt",
        fake_interrupt,
    )


def test_scoped_proposal_requests_bound_approval(
    monkeypatch: pytest.MonkeyPatch,
    state: WorkflowState,
    asset: ObservedAsset,
    capabilities: CapabilityRegistry,
    scope: ScopePolicy,
) -> None:
    captured: dict[str, Any] = {}
    install_interrupt(
        monkeypatch,
        captured,
    )

    runtime = FakeRuntime(
        approved=True,
    )

    result = request_validation_approval(
        runtime=runtime,
        state=state,
        asset=asset,
        scope=scope,
        capabilities=capabilities,
    )

    assert result == {
        "status": "approved",
    }
    assert captured["gate"] == "validation"
    assert captured["asset_id"] == "lab-api"
    assert captured["proposal"] == state["proposal"]
    assert len(captured["binding"]) == 64
    assert runtime.checked == [
        (
            "validation",
            captured["binding"],
        )
    ]


def test_resume_payload_cannot_grant_red_approval(
    monkeypatch: pytest.MonkeyPatch,
    state: WorkflowState,
    asset: ObservedAsset,
    capabilities: CapabilityRegistry,
    scope: ScopePolicy,
) -> None:
    captured: dict[str, Any] = {}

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

    result = request_validation_approval(
        runtime=runtime,
        state=state,
        asset=asset,
        scope=scope,
        capabilities=capabilities,
    )

    assert result == {
        "status": "cancelled",
    }


def test_scope_failure_occures_before_interrupt(
    monkeypatch: pytest.MonkeyPatch,
    state: WorkflowState,
    asset: ObservedAsset,
    capabilities: CapabilityRegistry,
) -> None:
    captured: dict[str, Any] = {}
    install_interrupt(
        monkeypatch,
        captured,
    )

    runtime = FakeRuntime(
        approved=True,
    )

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
    ):
        request_validation_approval(
            runtime=runtime,
            state=state,
            asset=asset,
            scope=wrong_scope,
            capabilities=capabilities,
        )

    assert captured == {}
    assert runtime.checked == []


def test_stop_blocks_recorded_red_approval(
    monkeypatch: pytest.MonkeyPatch,
    state: WorkflowState,
    asset: ObservedAsset,
    capabilities: CapabilityRegistry,
    scope: ScopePolicy,
) -> None:
    captured: dict[str, Any] = {}
    install_interrupt(
        monkeypatch,
        captured,
    )

    runtime = FakeRuntime(
        approved=True,
        stopped=True,
    )

    result = request_validation_approval(
        runtime=runtime,
        state=state,
        asset=asset,
        scope=scope,
        capabilities=capabilities,
    )

    assert result == {
        "status": "cancelled",
    }
