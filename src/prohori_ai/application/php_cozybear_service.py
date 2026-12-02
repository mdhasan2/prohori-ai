"""Run the pinned Cozybear PoC against its own local PHP target."""

import hashlib
import os
import re
import subprocess
import sys
from collections.abc import Callable
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from threading import Lock
from time import monotonic

from prohori_ai.domain.php_demo import (
    PhpCozybearReadiness,
    PhpCozybearTargetAvailable,
    PhpCozybearTargetStatus,
    PhpCozybearTargetUnavailable,
    PhpValidationResult,
)

POC_REVISION = "6f4b4190d773c9a50330002ef54a1efaf9bc47e5"
POC_SHA256 = "e1bfd84beebdc507f0bcef4987137345ea62783fe8e04edf860301e7a0f5d17b"

LAB_DIR = Path(__file__).resolve().parents[3] / "labs" / "CVE-2026-109618" / "cozybear"
POC_PATH = LAB_DIR / "exploit.py"
PROOF_DIR = LAB_DIR / "out"
PROOF_FILE = PROOF_DIR / "p1"
TARGET_URL = "http://127.0.0.1:18083/index.php"

_validation_lock = Lock()


def cozybear_configured() -> bool:
    if os.environ.get("PROHORI_CVE_2026_109618_COZYBEAR_ENABLED") != "1":
        return False

    try:
        return (
            POC_PATH.is_file()
            and not POC_PATH.is_symlink()
            and hashlib.sha256(POC_PATH.read_bytes()).hexdigest() == POC_SHA256
            and PROOF_DIR.is_dir()
            and not PROOF_DIR.is_symlink()
            and os.access(PROOF_DIR, os.W_OK)
        )
    except OSError:
        return False


def get_cozybear_readiness() -> PhpCozybearReadiness:
    enabled = cozybear_configured()
    return PhpCozybearReadiness(
        poc_revision=POC_REVISION,
        readiness="configured" if enabled else "not_configured",
        execution_enabled=enabled,
    )


def get_cozybear_target_status() -> PhpCozybearTargetStatus:
    connection = HTTPConnection("127.0.0.1", 18083, timeout=3.0)

    try:
        connection.request(
            "GET",
            "/index.php",
            headers={"Connection": "close"},
        )
        response = connection.getresponse()
        body = response.read(17)

        if response.status != 200 or body != b"OK\n":
            return PhpCozybearTargetUnavailable(reason="invalid_response")

        return PhpCozybearTargetAvailable()
    except TimeoutError:
        return PhpCozybearTargetUnavailable(reason="timeout")
    except OSError:
        return PhpCozybearTargetUnavailable(reason="unavailable")
    except (HTTPException, ValueError):
        return PhpCozybearTargetUnavailable(reason="invalid_response")
    finally:
        connection.close()


def run_cozybear_validation(
    stop_requested: Callable[[], bool] | None = None,
) -> PhpValidationResult:
    if not cozybear_configured():
        return PhpValidationResult(
            status="unavailable",
            reason="validation_not_configured",
        )

    target = get_cozybear_target_status()
    if target.status != "available":
        return PhpValidationResult(
            status="unavailable",
            reason=f"target_{target.reason}",
        )

    if not _validation_lock.acquire(blocking=False):
        return PhpValidationResult(
            status="unavailable",
            reason="validation_already_running",
        )

    if stop_requested is not None and stop_requested():
        return PhpValidationResult(
            status="unavailable",
            reason="emergency_stop_active",
        )

    try:
        try:
            PROOF_FILE.unlink(missing_ok=True)
        except OSError:
            return PhpValidationResult(
                status="unavailable",
                reason="proof_dir_not_writable",
            )

        command = [
            sys.executable,
            str(POC_PATH),
            "--url",
            TARGET_URL,
            "--cmd",
            "id>/out/p1",
            "--proof",
            str(PROOF_FILE),
            "--retries",
            "5",
            "--timeout",
            "30",
        ]

        try:
            with subprocess.Popen(  # noqa: S603
                command,
                cwd=LAB_DIR,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            ) as process:
                deadline = monotonic() + 600

                while True:
                    if stop_requested is not None and stop_requested():
                        process.terminate()
                        try:
                            process.communicate(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.communicate()
                        return PhpValidationResult(
                            status="unavailable",
                            reason="emergecy_stop_active",
                        )

                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        process.kill()
                        process.communicate()
                        return PhpValidationResult(
                            status="failed",
                            reason="poc_timeout",
                        )

                    try:
                        stdout, stderr = process.communicate(timeout=min(0.25, remaining))
                        returncode = process.returncode
                        break
                    except subprocess.TimeoutExpired:
                        continue
        except OSError:
            return PhpValidationResult(
                status="unavailable",
                reason="poc_launch_failed",
            )

        print(f"Cozybear PoC exit code: {returncode}", file=sys.stderr)
        print(f"Cozybear PoC stderr: {stderr[-4000:]}", file=sys.stderr)
        print(f"Cozybear PoC stdout: {stdout[-4000:]}", file=sys.stderr)

        try:
            proof = PROOF_FILE.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            proof = ""

        if returncode == 0 and re.fullmatch(
            r"uid=\d+\([^)]+\) gid=\d+\([^)]+\)(?: groups=.*)?",
            proof,
        ):
            return PhpValidationResult(
                status="success",
                reason="proof_observed",
                proof=proof,
            )

        stderr_lower = stderr.lower()
        for marker, reason in (
            ("heap leak failed", "heap_leak_failed"),
            ("libphp leak failed", "libphp_leak_failed"),
            ("no proof produced", "proof_not_observed"),
        ):
            if marker in stderr_lower:
                return PhpValidationResult(status="failed", reason=reason)

        return PhpValidationResult(
            status="failed",
            reason="proof_not_observed",
        )
    finally:
        _validation_lock.release()
