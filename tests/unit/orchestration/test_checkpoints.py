from pathlib import Path
from uuid import uuid4

import pytest
from langgraph.types import Command

from prohori_ai.application.local_workflow import Runtime, build_graph
from prohori_ai.orchestration.checkpoints import (
    API_CHECKPOINT_FILE,
    CLI_CHECKPOINT_FILE,
    checkpoint_config,
    open_checkpointer,
)


@pytest.mark.parametrize(
    "filename",
    [API_CHECKPOINT_FILE, CLI_CHECKPOINT_FILE],
)
def test_open_checkpointer_preserves_existing_database_names(
    tmp_path: Path,
    filename: str,
) -> None:
    with open_checkpointer(tmp_path, filename):
        pass

    assert (tmp_path / filename).is_file()


def test_checkpoint_config_uses_run_id_as_thread_id() -> None:
    run_id = str(uuid4())

    assert checkpoint_config(run_id) == {
        "configurable": {
            "thread_id": run_id,
        }
    }


def test_pending_interrupt_survives_reopened_checkpointer(
    tmp_path: Path,
) -> None:
    run_id = str(uuid4())

    assert checkpoint_config(run_id) == {
        "configurable": {
            "thread_id": run_id,
        }
    }


def test_pending_interrupt_survives_reopened_checkpointer(
    tmp_path: Path,
) -> None:
    run_id = str(uuid4())
    config = checkpoint_config(run_id)

    first_runtime = Runtime(tmp_path, run_id)

    try:
        with open_checkpointer(
            tmp_path,
            API_CHECKPOINT_FILE,
        ) as saver:
            graph = build_graph(first_runtime, saver)
            first = graph.invoke(
                {"status": "created"},
                config,
            )

            assert first["__interrupt__"][0].value["gate"] == "investigation"
    finally:
        first_runtime.close()

    second_runtime = Runtime(tmp_path, run_id)

    try:
        with open_checkpointer(
            tmp_path,
            API_CHECKPOINT_FILE,
        ) as saver:
            graph = build_graph(second_runtime, saver)
            snapshot = graph.get_state(config)

            assert snapshot.interrupts[0].value["gate"] == "investigation"

            resumed = graph.invoke(
                Command(resume="operator_recorded"),
                config,
            )

            # The resume signal does not grant authorization.
            assert resumed["status"] == "cancelled"
    finally:
        second_runtime.close()
