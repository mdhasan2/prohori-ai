import http.client

from prohori_ai.orchestration.state import (
    FailureCode,
    WorkflowState,
)


def classify_failure(exc: Exception) -> FailureCode:
    """Map handled execution exceptions to stable workflow failure codes."""
    if isinstance(exc, TimeoutError):
        return "timeout"

    if isinstance(exc, http.client.HTTPException):
        return "http_error"

    if isinstance(exc, OSError):
        return "io_error"

    return "invalid_state"


def failed_state(
    *,
    code: FailureCode,
    message: str,
) -> WorkflowState:
    """Create a terminal workflow failure update."""
    return {
        "status": "failed",
        "failure_code": code,
        "error": message,
    }


def mark_failed(
    state: WorkflowState,
    *,
    code: FailureCode,
    message: str,
) -> WorkflowState:
    """Apply a structured terminal failure to an existing state update."""
    state["status"] = "failed"
    state["failure_code"] = code
    state["error"] = message

    return state
