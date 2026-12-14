from pathlib import Path

from prohori_ai.application.local_workflow_service import (
    LocalWorkflowService,
)
from prohori_ai.orchestration.checkpoints import (
    CLI_CHECKPOINT_FILE,
)


def test_service_reopens_and_resumes_pending_cli_run(
    tmp_path: Path,
) -> None:
    first_service = LocalWorkflowService(
        tmp_path,
        checkpoint_file=CLI_CHECKPOINT_FILE,
    )

    created = first_service.create_run()
    pending = created["pending_approval"]

    assert pending is not None
    assert pending["gate"] == "investigation"

    second_service = LocalWorkflowService(
        tmp_path,
        checkpoint_file=CLI_CHECKPOINT_FILE,
    )

    reopoened = second_service.get_run(
        created["run_id"],
    )

    assert reopoened["run_id"] == created["run_id"]
    assert reopoened["status"] == "awaiting_approval"
    assert reopoened["pending_approval"] == pending

    rejected = second_service.decide(
        run_id=created["run_id"],
        expected_gate=pending["gate"],
        expected_binding=pending["binding"],
        approved=False,
    )

    assert rejected["status"] == "cancelled"
    assert rejected["pending_approval"] is None
