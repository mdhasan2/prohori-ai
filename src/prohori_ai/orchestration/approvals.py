from typing import Any, Literal, Protocol, TypedDict

from langgraph.types import interrupt

from prohori_ai.orchestration.state import WorkflowState

ApprovalGate = Literal["investigation", "validation"]


class ApprovalRequest(TypedDict):
    gate: ApprovalGate
    binding: str
    asset_id: str
    operation: str
    proposal: dict[str, Any] | None


class TrustedApprovalRuntime(Protocol):
    """Minimum trusted runtime behavior requested by an approval gate."""

    def approved(
        self,
        gate: str,
        binding: str,
    ) -> bool: ...

    def stopped(self) -> bool: ...


def request_approval(
    *,
    runtime: TrustedApprovalRuntime,
    state: WorkflowState,
    gate: ApprovalGate,
    binding: str,
    asset_id: str,
    operation: str,
) -> WorkflowState:
    """Interrupt for review, then consult only the trusted approval record."""
    request = ApprovalRequest(
        gate=gate,
        binding=binding,
        asset_id=asset_id,
        operation=operation,
        proposal=state.get("proposal"),
    )

    interrupt(request)

    # The resume payload is only a wake-up signal. Authorization comes from
    # the operator-owned approval database and remains subject to STOP.
    allowed = runtime.approved(gate, binding) and not runtime.stopped()

    return {
        "status": "approved" if allowed else "cancelled",
    }
