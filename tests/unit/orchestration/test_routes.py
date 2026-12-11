import pytest
from langgraph.graph import END

from prohori_ai.orchestration.routes import (
    route_after_red,
    route_after_scope_gate,
    route_after_validate_gate,
)
from prohori_ai.orchestration.state import ScenarioId, WorkflowState


@pytest.mark.parametrize(
    ("scenario_id", "expected"),
    [
        ("path_traversal", "red"),
        ("cozybear_php", "php_red"),
        ("bookworm_php", "bookworm_red"),
    ],
)
def test_scope_gate_routes_to_scenario_agent(
    scenario_id: ScenarioId,
    expected: str,
) -> None:
    state: WorkflowState = {
        "status": "approved",
        "scenario_id": scenario_id,
    }

    assert route_after_scope_gate(state) == expected


def test_scope_gate_stops_when_not_approved() -> None:
    state: WorkflowState = {
        "status": "cancelled",
        "scenario_id": "path_traversal",
    }

    assert route_after_scope_gate(state) == END


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("proposed", "validation_gate"),
        ("failed", END),
        ("cancelled", END),
    ],
)
def test_red_result_controls_validation_gate(
    status: str,
    expected: str,
) -> None:
    state: WorkflowState = {"status": status}

    assert route_after_red(state) == expected


@pytest.mark.parametrize(
    ("scenario_id", "expected"),
    [
        ("path_traversal", "validate"),
        ("cozybear_php", "php_validate"),
        ("bookworm_php", "bookworm_validate"),
    ],
)
def test_validation_gate_routes_to_scenario_executor(
    scenario_id: ScenarioId,
    expected: str,
) -> None:
    state: WorkflowState = {
        "status": "approved",
        "scenario_id": scenario_id,
    }

    assert route_after_validate_gate(state) == expected


def test_validation_gate_stopes_when_not_approved() -> None:
    state: WorkflowState = {
        "status": "cancelled",
        "scenario_id": "cozybear_php",
    }

    assert route_after_validate_gate(state) == END
