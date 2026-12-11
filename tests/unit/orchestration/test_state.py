from prohori_ai.application.local_workflow import State
from prohori_ai.orchestration.state import WorkflowState


def test_active_workflow_reexports_canonical_state() -> None:
    assert State is WorkflowState


def test_workflow_state_accepts_current_initial_state() -> None:
    state: WorkflowState = {
        "status": "created",
        "scenario_id": "path_traversal",
    }

    assert state == {
        "status": "created",
        "scenario_id": "path_traversal",
    }
