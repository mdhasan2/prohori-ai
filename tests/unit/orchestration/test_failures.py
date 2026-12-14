import http.client

import pytest

from prohori_ai.orchestration.failures import (
    classify_failure,
    failed_state,
    mark_failed,
)
from prohori_ai.orchestration.state import (
    FailureCode,
    WorkflowState,
)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (TimeoutError("deadline"), "timeout"),
        (
            http.client.HTTPException("protocol"),
            "http_error",
        ),
        (OSError("socket"), "io_error"),
        (ValueError("binding"), "invalid_state"),
    ],
)
def test_classify_failure_returns_stable_code(
    exc: Exception,
    expected: FailureCode,
) -> None:
    assert classify_failure(exc) == expected


def test_failed_state_is_terminal_and_structured() -> None:
    assert failed_state(
        code="timeout",
        message="Tool deadline exceeded",
    ) == {
        "status": "failed",
        "failure_code": "timeout",
        "error": "Tool deadline exceeded",
    }


def test_mark_failed_preserves_existing_evidence() -> None:
    state: WorkflowState = {
        "status": "inconclusive",
        "evidence": [
            {
                "evidence_id": "evidence-1",
            }
        ],
    }

    result = mark_failed(
        state,
        code="tool_unavailable",
        message="Local lab unavailable",
    )

    assert result == {
        "status": "failed",
        "failure_code": "tool_unavailable",
        "error": "Local lab unavailable",
        "evidence": [
            {
                "evidence_id": "evidence-1",
            }
        ],
    }
