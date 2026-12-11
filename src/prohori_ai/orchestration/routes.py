from langgraph.graph import END

from prohori_ai.orchestration.state import WorkflowState


def route_after_scope_gate(state: WorkflowState) -> str:
    """Select the passive investigation node after scope approval."""
    if state.get("status") != "approved":
        return END

    scenario = state.get("scenario_id", "path_traversal")

    if scenario == "cozybear_php":
        return "php_red"

    if scenario == "bookworm_php":
        return "bookworm_red"

    return "red"


def route_after_red(state: WorkflowState) -> str:
    """Continue only when passive investigation produced a proposal."""
    return "validation_gate" if state.get("status") == "proposed" else END


def route_after_validate_gate(state: WorkflowState) -> str:
    """Select the scenario-specific executor after validation approval."""
    if state.get("status") != "approved":
        return END

    scenario = state.get("scenario_id", "path_traversal")

    if scenario == "cozybear_php":
        return "php_validate"

    if scenario == "bookworm_php":
        return "bookworm_validate"

    return "validate"
