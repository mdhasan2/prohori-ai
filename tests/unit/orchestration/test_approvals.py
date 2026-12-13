from typing import Any

import pytest

import prohori_ai.orchestration.approvals as approvals_module
from prohori_ai.orchestration.approvals import (
    ApprovalRequest,
    request_approval,
)
from prohori_ai.orchestration.state import WorkflowState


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
        self.checked.append((gate, binding))
        return self.approved_value

    def stopped(self) -> bool:
        return self.stopped_value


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


def test_request_approval_emits_bound_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}
    install_interrupt(monkeypatch, captured)
    runtime = FakeRuntime(approved=True)
    state: WorkflowState = {
        "proposal": {
            "proposal_id": "proposal-1",
        }
    }

    result = request_approval(
        runtime=runtime,
        state=state,
        gate="validation",
        binding="binding-1",
        asset_id="lab-api",
        operation="GET fixed local target",
    )

    assert captured == {
        "gate": "validation",
        "binding": "binding-1",
        "asset_id": "lab-api",
        "operation": "GET fixed local target",
        "proposal": {
            "proposal_id": "proposal-1",
        },
    }

    assert runtime.checked == [
        ("validation", "binding-1"),
    ]
    assert result == {"status": "approved"}


def test_resume_payload_cannot_grant_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    install_interrupt(
        monkeypatch,
        captured,
        resume_payload={"approved": True},
    )

    runtime = FakeRuntime(approved=False)

    result = request_approval(
        runtime=runtime,
        state={},
        gate="investigation",
        binding="scope-binding",
        asset_id="lab-api",
        operation="Inspect fixed local target",
    )

    assert result == {"status": "cancelled"}
    assert runtime.checked == [
        ("investigation", "scope-binding"),
    ]


def test_emergency_stop_blocks_recorded_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}
    install_interrupt(monkeypatch, captured)
    runtime = FakeRuntime(
        approved=True,
        stopped=True,
    )

    result = request_approval(
        runtime=runtime,
        state={},
        gate="investigation",
        binding="scope-binding",
        asset_id="lab-api",
        operation="Inspect fixed local target",
    )

    assert result == {"status": "cancelled"}
