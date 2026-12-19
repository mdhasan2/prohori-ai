from typing import Any, Literal, TypedDict

ScenarioId = Literal["path_traversal", "cozybear_php", "bookworm_php"]

FailureCode = Literal[
    "timeout",
    "http_error",
    "io_error",
    "invalid_state",
    "tool_unavailable",
]


class WorkflowState(TypedDict, total=False):
    """Checkpointable state used by the controlled workflow."""

    status: str
    asset_id: str
    asset: dict[str, Any]

    hypothesis: dict[str, Any]
    proposal: dict[str, Any]
    evidence: list[dict[str, Any]]

    validation_result: dict[str, Any]
    finding: dict[str, Any]

    error: str
    failure_code: FailureCode
    scenario_id: ScenarioId
    discovery_selection: dict[str, str]
    blue_assessment: dict[str, Any]


class SupervisorState(TypedDict):
    """Checkpointable state shared between supervisor nodes."""

    investigation_id: str
    asset_id: str

    current_stage: str

    observation_id: str | None
    finding_id: str | None

    validation_approval_id: str | None
    remidiation_approval_id: str | None

    validation_succeeded: bool | None
    remidiation_succeeded: bool | None
    verification_succeeded: bool | None

    failure_code: str | None
    failure_reason: str | None
