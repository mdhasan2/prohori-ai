"""Read-only metadata for the planned PHP demonstration."""

import hashlib
import os
import re
import subprocess
import sys
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from threading import Lock
from time import monotonic

from prohori_ai.domain.php_demo import (
    PhpBookwormAvailable,
    PhpBookwormStatus,
    PhpBookWormUnavailable,
    PhpDemoReadiness,
    PhpLabAvailable,
    PhpLabHealth,
    PhpLabUnavailable,
    PhpPocCompatibility,
    PhpValidationResult,
)
from prohori_ai.infrastructure.php_bookworm_health import read_php_bookworm_observation
from prohori_ai.infrastructure.php_lab_health import read_php_lab_observation

POC_REVISION = "df8b16fe69ab7218f496b5d88127253fc90ff92e"
POC_SHA256 = "ac58c5ab5a487af59a26625e458af9b115b1e7041b190e048d9b4c9ef2109378"

LAB_DIR = Path(__file__).resolve().parents[3] / "labs" / "CVE-2026-109618" / "eness-bookworm"
POC_PATH = LAB_DIR / "poc_109618.py"
PROOF_DIR = LAB_DIR / "out"
PROOF_FILE = PROOF_DIR / "p1"
TARGET_URL = "http://127.0.0.1:18082/index.php"
POC_COMMAND = "id>/out/p1"
POC_RETRIES = 2
POC_TIMEOUT = 20

_validation_lock = Lock()


def validation_configured() -> bool:
    if os.environ.get("PROHORI_PHP_VALIDATION_ENABLED") != "1":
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


def get_php_demo_readiness() -> PhpDemoReadiness:
    """Report configuration without contacting a target or starting a run."""
    enabled = validation_configured()
    return PhpDemoReadiness(
        poc_revision=POC_REVISION,
        readiness="configured" if enabled else "not_configured",
        execution_enabled=enabled,
    )


def get_php_lab_health() -> PhpLabHealth:
    """Observe fixture health without changing readiness or inventory."""
    try:
        observation = read_php_lab_observation()
    except TimeoutError:
        return PhpLabUnavailable(reason="timeout")
    except OSError:
        return PhpLabUnavailable(reason="unreachable")
    except (HTTPException, ValueError):
        return PhpLabUnavailable(reason="invalid_response")

    return PhpLabAvailable(observation=observation)


def get_php_poc_compatibility() -> PhpPocCompatibility:
    """Report the reviewed manifest's mismatch with the pinned profile."""
    return PhpPocCompatibility(observed_architecture="linux/amd64")


def get_php_bookworm_status() -> PhpBookwormStatus:
    try:
        observation = read_php_bookworm_observation()
    except TimeoutError:
        return PhpBookWormUnavailable(reason="timeout")
    except OSError:
        return PhpBookWormUnavailable(reason="unreachable")
    except (HTTPException, ValueError):
        return PhpBookWormUnavailable(reason="invalid_response")

    runtime_requirements_match = (
        observation.php_version == "8.4.26"
        and observation.sapi == "apache2handler"
        and observation.architecture == "x86_64"
        and observation.distribution_id == "debian"
        and observation.distribution_version == "12"
        and observation.apache_version.startswith("Apache/2.4.")
        and observation.prefork_loaded
        and observation.memory_limit == "8M"
        and observation.max_input_vars == "1000"
        and observation.session_upload_progress_enabled
    )

    return PhpBookwormAvailable(
        profile_match=runtime_requirements_match,
        observation=observation,
    )


def run_php_validation(
    stop_requested: Callable[[], bool] | None = None,
) -> PhpValidationResult:
    """Run the piined PoC against the fixed loopback fixture only."""
    if not validation_configured():
        return PhpValidationResult(status="unavailable", reason="validation_not_configured")

    status = get_php_bookworm_status()
    if status.status != "available" or not status.profile_match:
        return PhpValidationResult(status="unavailable", reason="bookworm_target_not_ready")

    if not _validation_lock.acquire(blocking=False):
        return PhpValidationResult(status="unavailable", reason="validation_already_running")

    if stop_requested is not None and stop_requested():
        return PhpValidationResult(status="unavailable", reason="emergency_stop_active")

    try:
        try:
            PROOF_FILE.unlink(missing_ok=True)
        except OSError:
            return PhpValidationResult(status="unavailable", reason="proof_dir_not_writable")
        command = [
            sys.executable,
            str(POC_PATH),
            "--url",
            TARGET_URL,
            "--profile",
            "bookworm",
            "--cmd",
            POC_COMMAND,
            "--proof-file",
            str(PROOF_FILE),
            "--no-auto-offsets",
            "--offsets-file",
            "",
            "--timeout",
            str(POC_TIMEOUT),
            "--retries",
            str(POC_RETRIES),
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
                            reason="emergency_stop_active",
                        )

                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        process.kill()
                        process.communicate()
                        return PhpValidationResult(status="failed", reason="poc_timeout")

                    try:
                        stdout, stderr = process.communicate(timeout=min(0.25, remaining))
                        returncode = process.returncode
                        break
                    except subprocess.TimeoutExpired:
                        continue
        except OSError:
            return PhpValidationResult(status="unavailable", reason="poc_launch_failed")

        print(f"PoC exit code: {returncode}", file=sys.stderr)
        print(f"PoC stderr: {stderr[-4000:]}", file=sys.stderr)
        print(f"PoC stdout: {stdout[-4000:]}", file=sys.stderr)

        try:
            proof = PROOF_FILE.read_text(encoding="utf-8").strip()
        except OSError:
            proof = ""

        if returncode == 0 and re.fullmatch(
            r"uid=\d+\([^\n)]*\) gid=\d+([^\n)]*\)(?: groups-.*)?",
            proof,
        ):
            return PhpValidationResult(status="success", reason="proof_observed", proof=proof)

        for marker, reason in (
            ("HEAP_LEAK_FAILED", "heap_leak_failed"),
            ("LIBPHP_LEAK_FAILED", "libphp_leak_failed"),
            ("EXPLOIT_FAILED", "proof_not_observed"),
        ):
            if marker in stderr:
                return PhpValidationResult(status="failed", reason=reason)

        return PhpValidationResult(status="failed", reason="proof_not_observed")
    finally:
        _validation_lock.release()
