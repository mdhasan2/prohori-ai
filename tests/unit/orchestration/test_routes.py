from pathlib import Path
from uuid import uuid4

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END

from prohori_ai.application.local_workflow import Runtime, build_graph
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


def test_active_graph_uses_only_named_routes(tmp_path: Path) -> None:
    runtime = Runtime(tmp_path, str(uuid4()))

    try:
        with SqliteSaver.from_conn_string(str(tmp_path / "graph.sqlite")) as saver:
            graph = build_graph(runtime, saver)

        assert {source: set(branches) for source, branches in graph.builder.branches.items()} == {
            "scope_gate": {"route_after_scope_gate"},
            "red": {"route_after_red"},
            "php_red": {"route_after_red"},
            "bookworm_red": {"route_after_red"},
            "validation_gate": {"route_after_validate_gate"},
        }
    finally:
        runtime.close()
