from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    """A fixed, finite set of execution attempts."""

    max_attempts: int

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

    def attempts(self) -> range:
        return range(1, self.max_attempts + 1)

    def exhausted(self, attempt: int) -> bool:
        return attempt >= self.max_attempts


@dataclass(frozen=True)
class TimeoutPolicy:
    """Timeouts for the complete tool call and each HTTP request."""

    tool_deadline_seconds: int
    request_timeout_seconds: int

    def __post_init__(self) -> None:
        if self.tool_deadline_seconds < 1:
            raise ValueError("tool_deadline_seconds must be at least 1")

        if self.request_timeout_seconds < 1:
            raise ValueError("request_timeout_seconds must be at least 1")

    def deadline(self, *, now: float) -> float:
        return now + self.tool_deadline_seconds

    @staticmethod
    def expired(
        deadline: float,
        *,
        now: float,
    ) -> bool:
        return now >= deadline


HTTP_RETRY_POLICY = RetryPolicy(max_attempts=2)

HTTP_TIMEOUT_POLICY = TimeoutPolicy(
    tool_deadline_seconds=8,
    request_timeout_seconds=3,
)
