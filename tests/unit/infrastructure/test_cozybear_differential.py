import hashlib
import subprocess
from unittest.mock import MagicMock

import pytest

from prohori_ai.infrastructure import cozybear_differential as lab

OUTPUT = "Vulnerable proof:\nuid=33(www-data) gid=33(www-data)\nRESULT: CONFIRMED\n"


def test_unready_lab_never_looks_up_docker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lab, "lab_ready", lambda: False)
    monkeypatch.setattr(
        lab.shutil,
        "which",
        lambda _name: pytest.fail("Docker accessed before lab preflight"),
    )

    result = lab.run_differential()

    assert result.status == "unavailable"
    assert result.reason == "differential_lab_not_configured"


@pytest.mark.parametrize(
    ("cleanup_rc", "expected_status", "expected_reason"),
    [
        (0, "success", "lab_differential_confirmed"),
        (1, "unavailable", "lab_cleanup_failed"),
    ],
)
def test_differential_runs_registered_command_and_always_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
    cleanup_rc: int,
    expected_status: str,
    expected_reason: str,
) -> None:
    commands: list[list[str]] = []

    monkeypatch.setattr(lab, "lab_ready", lambda: True)
    monkeypatch.setattr(lab.shutil, "which", lambda _name: "/usr/bin/docker")

    def fake_popen(command: list[str], **_kwargs: object) -> MagicMock:
        commands.append(command)
        process = MagicMock()
        process.communicate.return_value = (OUTPUT, None)
        process.returncode = 0
        opened = MagicMock()
        opened.__enter__.return_value = process
        return opened

    def fake_run(
        command: list[str],
        **_kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(
            command,
            cleanup_rc,
            stdout="",
            stderr="",
        )

    monkeypatch.setattr(lab.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(lab.subprocess, "run", fake_run)

    result = lab.run_differential(stop_requested=lambda: False)

    assert commands == [
        [
            "/usr/bin/docker",
            "compose",
            "-p",
            lab.PROJECT,
            "up",
            "--build",
            "--abort-on-container-exit",
            "--exit-code-from",
            "attacker",
        ],
        [
            "/usr/bin/docker",
            "compose",
            "-p",
            lab.PROJECT,
            "down",
            "-v",
        ],
    ]
    assert result.status == expected_status
    assert result.reason == expected_reason

    if cleanup_rc == 0:
        assert result.proof == "uid=33(www-data) gid=33(www-data)"
        assert (
            result.output_sha256
            == hashlib.sha256(
                OUTPUT.encode("utf-8"),
            ).hexdigest()
        )

    # A subsequent authorized run must be able to acquire the lock.
    assert lab._lock.acquire(blocking=False)
    lab._lock.release()
