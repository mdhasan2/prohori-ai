import pytest

from prohori_ai.orchestration.execution import (
    RetryPolicy,
    TimeoutPolicy,
)


def test_retry_policy_produces_finite_one_based_attempts() -> None:
    policy = RetryPolicy(max_attempts=2)

    assert list(policy.attempts()) == [1, 2]
    assert not policy.exhausted(1)
    assert policy.exhausted(2)


def test_retry_policy_rejects_unbounded_zero_attempt_configuration() -> None:
    with pytest.raises(ValueError, match="max_attempts"):
        RetryPolicy(max_attempts=0)


def test_timeout_policy_calculates_fixed_deadline() -> None:
    policy = TimeoutPolicy(
        tool_deadline_seconds=8,
        request_timeout_seconds=3,
    )

    assert policy.deadline(now=10.0) == 18.0
    assert not policy.expired(18.0, now=17.999)
    assert policy.expired(18.0, now=18.0)


@pytest.mark.parametrize(
    ("tool_deadline", "request_timeout", "message"),
    [
        (0, 3, "tool_deadline_seconds"),
        (8, 0, "request_timeout_seconds"),
    ],
)
def test_timeout_policy_rejects_non_positive_values(
    tool_deadline: int,
    request_timeout: int,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        TimeoutPolicy(
            tool_deadline_seconds=tool_deadline,
            request_timeout_seconds=request_timeout,
        )
