import pytest

from prohori_ai.orchestration.execution import RetryPolicy


def test_retry_policy_produces_finite_one_based_attempts() -> None:
    policy = RetryPolicy(max_attempts=2)

    assert list(policy.attempts()) == [1, 2]
    assert not policy.exhausted(1)
    assert policy.exhausted(2)


def test_retry_policy_rejects_unbounded_zero_attempt_configuration() -> None:
    with pytest.raises(ValueError, match="max_attempts"):
        RetryPolicy(max_attempts=0)
