from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver

CheckpointFile = Literal["checkpoint.sqlite", "checkpoints.sqlite"]

API_CHECKPOINT_FILE: CheckpointFile = "checkpoint.sqlite"
CLI_CHECKPOINT_FILE: CheckpointFile = "checkpoints.sqlite"


def checkpoint_config(run_id: str) -> RunnableConfig:
    """Bind every graph operation for a run to one stable LangGraph thread."""
    return {"configurable": {"thread_id": run_id}}


@contextmanager
def open_checkpointer(
    directory: Path,
    filename: CheckpointFile,
) -> Iterator[SqliteSaver]:
    """Open the existing SQLite checkpointer without changing its filename."""
    directory.mkdir(parents=True, exist_ok=True)
    checkpoint_path = directory / filename

    with SqliteSaver.from_conn_string(str(checkpoint_path)) as saver:
        yield saver
