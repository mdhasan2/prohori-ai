"""Local HTTP interface for the existing human-governed workflow."""

from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mcp.server import MCPServer
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response

from prohori_ai.application.inventory_service import InventoryService
from prohori_ai.application.local_workflow_service import (
    LocalWorkflowService,
    RunNotFoundError,
    WorkflowConflictError,
)
from prohori_ai.application.php_cozybear_service import (
    get_cozybear_readiness,
    get_cozybear_target_status,
    run_cozybear_validation,
)
from prohori_ai.application.php_demo_service import (
    get_php_bookworm_status,
    get_php_demo_readiness,
    get_php_lab_health,
    get_php_poc_compatibility,
)
from prohori_ai.application.red_discovery_service import RedDiscoveryService
from prohori_ai.domain.php_demo import (
    PhpBookwormStatus,
    PhpCozybearReadiness,
    PhpCozybearTargetStatus,
    PhpDemoReadiness,
    PhpLabHealth,
    PhpPocCompatibility,
)
from prohori_ai.domain.poc_discovery import DiscoveryReview
from prohori_ai.domain.security_asset import SecurityAsset
from prohori_ai.infrastructure.mcp_poc_catalog import McpPoCCatalog
from prohori_ai.mcp.pocs.server import create_poc_catalog_server


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateRunRequest(StrictModel):
    scenario_id: Literal["path_traversal", "cozybear_php", "bookworm_php"] = "path_traversal"


class HealthResponse(StrictModel):
    status: Literal["ok"] = "ok"
    access_mode: Literal["local_only"] = "local_only"
    identity_mode: Literal["unconfigured"] = "unconfigured"


class PendingApprovalResponse(StrictModel):
    gate: Literal["investigation", "validation"]
    binding: str
    asset_id: str
    operation: str
    proposal: dict[str, Any] | None


class RunResponse(StrictModel):
    run_id: UUID
    status: str
    pending_approval: PendingApprovalResponse | None
    state: dict[str, Any]
    stopped: bool


class DecisionRequest(StrictModel):
    expected_gate: Literal["investigation", "validation"]
    expected_binding: str = Field(min_length=1, max_length=4096)
    approved: bool = Field(strict=True)


class AuditEventResponse(StrictModel):
    id: int
    at: str
    action: str
    details: dict[str, Any]


class StopResponse(StrictModel):
    stopped: bool


class ErrorResponse(StrictModel):
    detail: str


class SelectDiscoveredPoCRequest(StrictModel):
    proposal_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {
        "model": ErrorResponse,
        "description": "The run does not exist.",
    },
    409: {
        "model": ErrorResponse,
        "description": "The operation conflicts with saved workflow state.",
    },
}


def create_app(
    directory: Path | None = None,
    allowed_origins: set[str] | None = None,
    poc_catalog_server: MCPServer | None = None,
) -> FastAPI:
    service = LocalWorkflowService(directory)
    inventory = InventoryService()
    catalog_server = (
        poc_catalog_server if poc_catalog_server is not None else create_poc_catalog_server()
    )
    discovery = RedDiscoveryService(
        McpPoCCatalog(catalog_server),
        inventory,
    )

    origins = (
        allowed_origins
        if allowed_origins is not None
        else {
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8000",
        }
    )

    app = FastAPI(
        title="Prohori AI Local Operator API",
        version="0.1.0",
        description=(
            "Single-operator interface for the fixed local lab workflow. "
            "Approvals and tool authorizaiton are enforced by the backend."
        ),
    )

    @app.get(
        "/health",
        tags=["system"],
    )
    def health_check() -> dict[str, str]:
        """Report whether the API process is avialable."""
        return {"status": "healthy"}

    @app.middleware("http")
    async def protect_mutations(
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        # This is the ASGI client address, not a browser-supplied header.
        if request.client is None or request.client.host not in {
            "127.0.0.1",
            "::1",
        }:
            return JSONResponse(
                status_code=403,
                content={"detail": "Local operator access only."},
            )

        # Apply Origin checks to reads as well as mutations.
        # Local non-browser clients may omit Origin.
        origin = request.headers.get("origin")
        if origin is not None and origin not in origins:
            return JSONResponse(
                status_code=403,
                content={"detail": "Request origin is not allowed."},
            )

        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            content_type = request.headers.get("content-type", "")
            media_type = content_type.split(";", 1)[0].strip().lower()

            if media_type != "application/json":
                return JSONResponse(
                    status_code=415,
                    content={"detail": "Use application/json."},
                )

        return await call_next(request)

    @app.exception_handler(WorkflowConflictError)
    async def workflow_conflict_handler(
        request: Request,
        exc: WorkflowConflictError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc)},
        )

    @app.get(
        "/api/health",
        response_model=HealthResponse,
        operation_id="getHealth",
    )
    def health() -> HealthResponse:
        return HealthResponse()

    @app.get(
        "/api/assets",
        response_model=list[SecurityAsset],
        tags=["inventory"],
        operation_id="listSecurityAssets",
        responses={
            403: {
                "model": ErrorResponse,
                "description": "The local access boundary rejected the request.",
            },
        },
    )
    def list_security_assets() -> list[SecurityAsset]:
        """Read inventory without invoking investigaiton or target tools."""
        return list(inventory.list_assets())

    @app.get(
        "/api/demos/php/readiness",
        response_model=PhpDemoReadiness,
        tags=["demos"],
        operation_id="getPhpDemoReadiness",
        responses={
            403: {
                "model": ErrorResponse,
                "description": "The local access boundary rejected the request.",
            },
        },
    )
    def php_demo_readiness() -> PhpDemoReadiness:
        """Read PHP demo metadata without starting a run or target tool."""
        return get_php_demo_readiness()

    @app.get(
        "/api/demos/php/lab-health",
        response_model=PhpLabHealth,
        tags=["demos"],
        operation_id="getPhpLabHealth",
        responses={
            403: {
                "model": ErrorResponse,
                "description": "The local access boundary rejected the request.",
            },
        },
    )
    def php_lab_health(response: Response) -> PhpLabHealth:
        """Check the fixed local fixture without starting a security run."""
        response.headers["Cache-Control"] = "no-store"
        return get_php_lab_health()

    @app.get(
        "/api/demos/php/poc-compatibility",
        response_model=PhpPocCompatibility,
        tags=["demos"],
        operation_id="getPhpPocCompatibility",
        responses={
            403: {
                "model": ErrorResponse,
                "description": "The local access boundary rejected the request.",
            },
        },
    )
    def php_poc_compatibility(response: Response) -> PhpPocCompatibility:
        """Return the recorded image comparison without contacting a target."""
        response.headers["Cache-Control"] = "no-store"
        return get_php_poc_compatibility()

    @app.get(
        "/api/demos/php/bookworm-status",
        response_model=PhpBookwormStatus,
        tags=["demos"],
        operation_id="getPhpBookwormStatus",
        responses={
            403: {
                "model": ErrorResponse,
                "description": "The local access boundary rejected the request.",
            },
        },
    )
    def php_bookworm_status(response: Response) -> PhpBookwormStatus:
        response.headers["Cache-Control"] = "no-store"
        return get_php_bookworm_status()

    @app.get(
        "/api/demos/php/cve-2026-109618/cozybear/readiness",
        response_model=PhpCozybearReadiness,
        tags=["demos"],
        operation_id="getCozybearReadiness",
    )
    def cozybear_readiness(response: Response) -> PhpCozybearReadiness:
        response.headers["Cache-Control"] = "no-store"
        return get_cozybear_readiness()

    @app.get(
        "/api/demos/php/cve-2026-109618/cozybear/target-status",
        response_model=PhpCozybearTargetStatus,
        tags=["demos"],
        operation_id="getCozybearTargetStatus",
    )
    def cozybear_target_status(response: Response) -> PhpCozybearTargetStatus:
        response.headers["Cache-Control"] = "no-store"
        return get_cozybear_target_status()

    @app.post(
        "/api/runs",
        response_model=RunResponse,
        status_code=201,
        responses=ERROR_RESPONSES,
        operation_id="createRun",
    )
    def create_run(body: CreateRunRequest) -> RunResponse:
        # Only a fixed scenario is selectable. Targets and tools remain
        # controlled by the backend.
        return RunResponse.model_validate(service.create_run(body.scenario_id))

    @app.get(
        "/api/runs/{run_id}",
        response_model=RunResponse,
        responses=ERROR_RESPONSES,
        operation_id="getRun",
    )
    def get_run(run_id: UUID) -> RunResponse:
        return RunResponse.model_validate(service.get_run(str(run_id)))

    @app.post(
        "/api/runs/{run_id}/decision",
        response_model=RunResponse,
        responses=ERROR_RESPONSES,
        operation_id="submitDecision",
    )
    def submit_decision(
        run_id: UUID,
        body: DecisionRequest,
    ) -> RunResponse:
        return RunResponse.model_validate(
            service.decide(
                run_id=str(run_id),
                expected_gate=body.expected_gate,
                expected_binding=body.expected_binding,
                approved=body.approved,
            )
        )

    @app.get(
        "/api/runs/{run_id}/audit",
        response_model=list[AuditEventResponse],
        responses=ERROR_RESPONSES,
        operation_id="getAudit",
    )
    def get_audit(run_id: UUID) -> list[AuditEventResponse]:
        return [
            AuditEventResponse.model_validate(event) for event in service.get_audit(str(run_id))
        ]

    @app.post(
        "/api/stop",
        response_model=StopResponse,
        operation_id="activateStop",
    )
    def activate_stop(body: StrictModel) -> StopResponse:
        return StopResponse.model_validate(service.activate_stop())

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost"],
        www_redirect=False,
    )

    @app.get(
        "/api/red/poc-candidates",
        response_model=DiscoveryReview,
        tags=["discovery"],
        operation_id="discoverDemoPhpPoCCandidates",
    )
    async def discover_demo_php_pocs(
        response: Response,
    ) -> DiscoveryReview:
        if (service.directory / "STOP").exists():
            raise WorkflowConflictError("Emergency stop is active.")

        response.headers["Cache-Control"] = "no-store"
        return await discovery.discover_demo_php()

    @app.post(
        "/api/red/poc-candidates/run",
        response_model=RunResponse,
        status_code=201,
        tags=["discovery"],
        operation_id="createRunFromDiscoveredPoC",
    )
    async def create_run_from_discovery(
        body: SelectDiscoveredPoCRequest,
    ) -> RunResponse:
        if (service.directory / "STOP").exists():
            raise WorkflowConflictError("Emergency stop is active.")

        try:
            selection = await discovery.select_demo_php(
                proposal_id=body.proposal_id,
                snapshot_sha256=body.snapshot_sha256,
            )
        except ValueError as exc:
            raise WorkflowConflictError(str(exc)) from exc

        return RunResponse.model_validate(
            service.create_run(
                "cozybear_php",
                discovery_selection=selection,
            )
        )

    return app


app = create_app()
