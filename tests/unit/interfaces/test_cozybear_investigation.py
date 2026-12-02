"""Cozybear requires bound approvals before its PoC runs."""

from collections.abc import Callable
from pathlib import Path

import pytest

from prohori_ai.application import local_workflow
from prohori_ai.application.local_workflow_service import (
    LocalWorkflowService,
    WorkflowConflictError,
)
from prohori_ai.domain.php_demo import PhpCozybearTargetAvailable, PhpValidationResult


@pytest.mark.parametrize(
    ("validation_result", "expected_status"),
    [
        (
            PhpValidationResult(
                status="success",
                reason="proof_observed",
                proof="uid=33(www-data) gid=33(www-data)",
            ),
            "completed",
        ),
        (
            PhpValidationResult(status="failed", reason="heap_leak_failed"),
            "inconclusive",
        ),
    ],
)
def test_cozybear_requires_bounc_approvals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    validation_result: PhpValidationResult,
    expected_status: str,
) -> None:
    calls: list[str] = []

    def target() -> PhpCozybearTargetAvailable:
        calls.append("target")
        return PhpCozybearTargetAvailable()

    def poc(*, stop_requested: Callable[[], bool]) -> PhpValidationResult:
        assert not stop_requested()
        calls.append("poc")
        return validation_result

    monkeypatch.setattr(local_workflow, "get_cozybear_target_status", target)
    monkeypatch.setattr(local_workflow, "run_cozybear_validation", poc)

    service = LocalWorkflowService(tmp_path)
    first = service.create_run("cozybear_php")
    run_id = first["run_id"]

    assert first["pending_approval"]["gate"] == "investigation"
    assert calls == []

    second = service.decide(
        run_id,
        "investigation",
        first["pending_approval"]["binding"],
        True,
    )
    assert second["pending_approval"]["gate"] == "validation"
    assert calls == ["target"]
    assert second["state"]["proposal"]["target_url"] == ("http://127.0.0.1:18083/index.php")

    with pytest.raises(WorkflowConflictError):
        service.decide(run_id, "validation", "wrong-binding", True)
    assert calls == ["target"]

    final = service.decide(
        run_id,
        "validation",
        second["pending_approval"]["binding"],
        True,
    )

    assert final["status"] == expected_status
    assert calls == ["target", "poc"]
    assert ("finding" in final["state"]) == (expected_status == "completed")
