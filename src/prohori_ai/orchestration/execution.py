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


HTTP_RETRY_POLICY = RetryPolicy(max_attempts=2)
