"""Cozybear requires bound approvals before its PoC runs."""

from collections.abc import Callable
from pathlib import Path

import pytest

from prohori_ai.application import local_workflow
from prohori_ai.application.local_workflow_service import (
    LocalWorkflowService,
    WorkflowConflictError,
)
from prohori_ai.domain.lab_differential import LabDifferentialResult
from prohori_ai.domain.php_demo import PhpCozybearTargetAvailable, PhpValidationResult


@pytest.mark.parametrize(
    ("validation_result", "expected_status"),
    [
        (
            LabDifferentialResult(
                status="success",
                reason="lab_differential_confirmed",
                proof="uid=33(www-data) gid=33(www-data)",
                vulnerable_proof_observed=True,
                fixed_proof_observed=False,
                fixed_healthy=True,
                output_sha256="a" * 64,
            ),
            "completed",
        ),
        (
            LabDifferentialResult(
                status="failed",
                reason="lab_differential_inconclusive",
            ),
            "inconclusive",
        ),
    ],
)
def test_cozybear_requires_bounc_approvals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    validation_result: LabDifferentialResult,
    expected_status: str,
) -> None:
    calls: list[str] = []

    def ready() -> bool:
        calls.append("ready")
        return True

    def poc(*, stop_requested: Callable[[], bool]) -> LabDifferentialResult:
        assert not stop_requested()
        calls.append("poc")
        return validation_result

    monkeypatch.setattr(local_workflow, "lab_ready", ready)
    monkeypatch.setattr(local_workflow, "run_differential", poc)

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
    assert calls == ["ready"]  # After investigation approval.
    assert second["state"]["proposal"]["target_url"] == (
        "lab://CVE-2026-109618/cozybear-differential"
    )

    with pytest.raises(WorkflowConflictError):
        service.decide(run_id, "validation", "wrong-binding", True)
    assert calls == ["ready"]

    final = service.decide(
        run_id,
        "validation",
        second["pending_approval"]["binding"],
        True,
    )

    assert final["status"] == expected_status
    assert calls == ["ready", "poc"]
    assert ("finding" in final["state"]) == (expected_status == "completed")
