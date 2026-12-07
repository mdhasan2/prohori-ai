"""One pinned local Compose lab; no request-supplied targets or commands."""

import hashlib
import logging
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from time import monotonic

from prohori_ai.domain.lab_differential import LabDifferentialResult

ASSET_ID = "demo-php-app"
CVE_ID = "CVE-2026-109618"
REPOSITORY = "cozybear-dev/cve-2026-109618"
REVISION = "6f4b4190d773c9a50330002ef54a1efaf9bc47e5"
LAB_REF = f"lab://{CVE_ID}/cozybear-differential"
PROJECT = "prohori-cozybear-differential"

LAB_DIR = Path(__file__).resolve().parents[3] / "labs" / CVE_ID / "cozybear-differential"

# File hashes from the pinned upstream revision.
EXPECTED_FILES = {
    "compose.yaml": "18c37704e0b7aa51542b3d307edef814a13a65f25df6b6997e2a4e40c05345eb",
    "attacker/run_demo.sh": "97c2072b473d45e8eb365129519296c17b9265a5e888eae7c73bd180467854a9",
    "attacker/exploit.py": "e1bfd84beebdc507f0bcef4987137345ea62783fe8e04edf860301e7a0f5d17b",
}
COMPOSE_SHA256 = EXPECTED_FILES["compose.yaml"]
logger = logging.getLogger(__name__)
_lock = Lock()


def lab_ready() -> bool:
    if os.environ.get("PROHORI_CVE_2026_109618_COZYBEAR_ENABLED") != "1":
        return False
    if not LAB_DIR.is_dir() or LAB_DIR.is_symlink():
        return False

    git = shutil.which("git")
    if git is None or shutil.which("docker") is None:
        return False

    try:
        for name, exepcted in EXPECTED_FILES.items():
            path = LAB_DIR / name
            if not path.is_file() or path.is_symlink():
                return False
            if hashlib.sha256(path.read_bytes()).hexdigest() != exepcted:
                return False

        head = subprocess.run(  # noqa: S603
            [git, "rev-parse", "HEAD"],
            cwd=LAB_DIR,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        status = subprocess.run(  # noqa: S603
            [git, "status", "--porcelain", "--untracked-files=all"],
            cwd=LAB_DIR,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False

    return (
        head.returncode == 0
        and head.stdout.strip() == REVISION
        and status.returncode == 0
        and not status.stdout.strip()
    )


def _terminate(process: subprocess.Popen[str]) -> None:
    process.terminate()
    try:
        process.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()


def run_differential(
    stop_requested: Callable[[], bool] | None = None,
) -> LabDifferentialResult:
    if not lab_ready():
        return LabDifferentialResult(
            status="unavailable",
            reason="differential_lab_not_configured",
        )

    docker = shutil.which("docker")
    if docker is None:
        return LabDifferentialResult(
            status="unavailable",
            reason="differential_lab_already_running",
        )
    if not _lock.acquire(blocking=False):
        return LabDifferentialResult(
            status="unavailable",
            reason="differential_lab_already_running",
        )

    prefix = [docker, "compose", "-p", PROJECT]
    up = [
        *prefix,
        "up",
        "--build",
        "--abort-on-container-exit",
        "--exit-code-from",
        "attacker",
    ]
    down = [*prefix, "down", "-v"]

    output = ""
    returncode: int | None = None
    reason = ""
    cleanup_ok = False

    try:
        try:
            if stop_requested is not None and stop_requested():
                reason = "emergency_stop_active"
            else:
                with subprocess.Popen(  # noqa: S603
                    up,
                    cwd=LAB_DIR,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                ) as process:
                    deadline = monotonic() + 600

                    while True:
                        if stop_requested is not None and stop_requested():
                            _terminate(process)
                            reason = "emergency_stop_active"
                            break

                        remaining = deadline - monotonic()
                        if remaining <= 0:
                            _terminate(process)
                            reason = "lab_timeout"
                            break

                        try:
                            output, _ = process.communicate(timeout=min(0.25, remaining))
                            returncode = process.returncode
                            break
                        except subprocess.TimeoutExpired:
                            continue
        except OSError:
            reason = "lab_launch_failed"
    finally:
        try:
            cleanup = subprocess.run(  # noqa: S603
                down,
                cwd=LAB_DIR,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            cleanup_ok = cleanup.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            cleanup_ok = False

        _lock.release()

    if not cleanup_ok:
        return LabDifferentialResult(
            status="unavailable",
            reason="lab_cleanup_failed",
        )

    if reason:
        return LabDifferentialResult(
            status="failed" if reason == "lab_timeout" else "unavailable",
            reason=reason,
        )

    output_digest = hashlib.sha256(output.encode("utf-8")).hexdigest()
    proof = re.search(
        r"uid=\d+\([^\n)]+\) gid=\d+\([^\n)]+\)",
        output,
    )
    confirmed = returncode == 0 and "RESULT: CONFIRMED" in output and proof is not None
    if confirmed and proof is not None:
        return LabDifferentialResult(
            status="success",
            reason="lab_differential_confirmed",
            proof=proof.group(0),
            vulnerable_proof_observed=True,
            fixed_proof_observed=False,
            fixed_healthy=True,
            output_sha256=output_digest,
        )

    logger.warning(
        "Cozybear differential inconclusive: attacker_rc=%s; output_tail=%r",
        returncode,
        output[-12_000:],
    )
    return LabDifferentialResult(
        status="failed",
        reason="lab_differential_inconclusive",
        output_sha256=output_digest,
    )
