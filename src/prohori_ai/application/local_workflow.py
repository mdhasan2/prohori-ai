import hashlib
import http.client
import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic, time
from typing import Any, Literal, TypedDict
from uuid import UUID, uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from prohori_ai.agents.blue.php_applicability import BluePhpAgent
from prohori_ai.agents.red.models import (
    BookwormValidationProposal,
    EvidenceKind,
    EvidenceRecord,
    HypothesisKind,
    PhpValidationProposal,
    SecurityHypothesis,
    ValidationKind,
    ValidationProposal,
)
from prohori_ai.agents.red.proposals import propose_validation
from prohori_ai.application.demo_exposures import demo_php_exposure
from prohori_ai.application.inventory_service import InventoryService
from prohori_ai.application.php_cozybear_service import (
    POC_REVISION as PHP_POC_REVISION,
)
from prohori_ai.application.php_cozybear_service import (
    POC_SHA256 as PHP_POC_SHA256,
)
from prohori_ai.application.php_cozybear_service import (
    TARGET_URL as PHP_TARGET_URL,
)
from prohori_ai.application.php_cozybear_service import (
    get_cozybear_target_status,
    run_cozybear_validation,
)
from prohori_ai.application.php_demo_service import (
    POC_COMMAND as BOOKWORM_COMMAND,
)
from prohori_ai.application.php_demo_service import (
    POC_RETRIES as BOOKWORM_RETRIES,
)
from prohori_ai.application.php_demo_service import (
    POC_REVISION as BOOKWORM_POC_REVISION,
)
from prohori_ai.application.php_demo_service import (
    POC_SHA256 as BOOKWORM_POC_SHA256,
)
from prohori_ai.application.php_demo_service import (
    POC_TIMEOUT as BOOKWORM_TIMEOUT,
)
from prohori_ai.application.php_demo_service import (
    TARGET_URL as BOOKWORM_TARGET_URL,
)
from prohori_ai.application.php_demo_service import (
    get_php_bookworm_status,
    run_php_validation,
)
from prohori_ai.domain.finding import Finding, FindingStatus
from prohori_ai.domain.lab_differential import LabDifferentialResult
from prohori_ai.domain.php_demo import PhpValidationResult
from prohori_ai.infrastructure.cozybear_differential import (
    COMPOSE_SHA256,
    LAB_REF,
    lab_ready,
    run_differential,
)
from prohori_ai.infrastructure.mcp_lab_executor import McpLabExecutor
from prohori_ai.mcp.security_testing.server import create_security_testing_server
from prohori_ai.policy.capabilities import CapabilityRegistry
from prohori_ai.policy.engine import PolicyEngine
from prohori_ai.policy.models import (
    ActionBudget,
    AuthorizationRequest,
    CapabilityClass,
    EmergencyStop,
    ScopePolicy,
    TargetRule,
    TargetRuleKind,
    ToolCapability,
)

ASSET_ID = "lab-api"

HOST = "127.0.0.1"
PORT = 18080

PUBLIC_PATH = "/files/readme.txt"

TRAVERSAL_PATH = "/files/../private/proof.txt"

PROOF_MARKER = "PROHORI_PATH_TRAVERSAL_PROOF"

SCOPE_BINDING = f"{ASSET_ID}|http|{HOST}|{PORT}|GET|{PUBLIC_PATH}|validate:{TRAVERSAL_PATH}"

ScenarioId = Literal["path_traversal", "cozybear_php", "bookworm_php"]

PHP_ASSET_ID = "demo-php-app"
PHP_PATH = "/index.php"
PHP_PORT = 18083
# PHP_COMMAND = "id>/out/p1"
PHP_COMMAND = "docker compose up --build --abort-on-container-exit --exit-code-from attacker"
# PHP_SCOPE_BINDING = (
#     f"{PHP_ASSET_ID}|http|{HOST}|{PHP_PORT}|GET|{PHP_PATH}|validate:{PHP_POC_SHA256}"
# )
PHP_SCOPE_BINDING = (
    f"{PHP_ASSET_ID}|local-compose|{PHP_POC_REVISION}|{COMPOSE_SHA256}|{PHP_POC_SHA256}"
)
BOOKWORM_SCOPE_BINDING = (
    f"{PHP_ASSET_ID}|http|{HOST}|18082|GET|{PHP_PATH}|validate:{BOOKWORM_POC_SHA256}"
)

MAX_ATTEMPTS = 2
ACTION_LIMIT = 4


class State(TypedDict, total=False):
    status: str
    hypothesis: dict[str, Any]
    proposal: dict[str, Any]
    evidence: list[dict[str, Any]]
    finding: dict[str, Any]
    error: str
    scenario_id: ScenarioId
    discovery_selection: dict[str, str]
    blue_assessment: dict[str, Any]


class HttpResult(TypedDict):
    status: int
    body: str


def proposal_binding(
    proposal: ValidationProposal | PhpValidationProposal,
) -> str:
    payload = json.dumps(proposal.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


LAB_RATIONALE = (
    f"Run the pinned local vulnerable/fixed/attacker lab; "
    f"compose sha256={COMPOSE_SHA256}. "
    "The lab result does not directly test the inventory service."
)


def php_rationale(state: State) -> str:
    selected = state.get("discovery_selection")
    if selected is None:
        return LAB_RATIONALE
    return (
        f"{LAB_RATIONALE} Selected proposal {selected['proposal_id']} "
        f"in snapshot {selected['snapshot_sha256']}"
    )


class Runtime:
    """Trusted operator runtime; never pass this object to a model."""

    def __init__(self, directory: Path, run_id: str) -> None:
        self.directory = directory
        self.run_id = str(UUID(run_id))
        directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(directory / "operator.sqlite")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS approvals "
            "(run_id TEXT, gate TEXT, binding TEXT, approved INTEGER, expires REAL, "
            "PRIMARY KEY(run_id, gate))"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS audit "
            "(id INTEGER PRIMARY KEY, run_id TEXT, at TEXT, action TEXT, details TEXT)"
        )
        self.db.commit()
        self.engine = PolicyEngine(
            CapabilityRegistry(
                [
                    ToolCapability(name="http_get", capability_class=CapabilityClass.PASSIVE),
                    ToolCapability(
                        name="active_validation", capability_class=CapabilityClass.ACTIVE
                    ),
                    ToolCapability(
                        name="php_target_observation",
                        capability_class=CapabilityClass.PASSIVE,
                    ),
                    ToolCapability(
                        name="cozybear_poc_validation",
                        capability_class=CapabilityClass.ACTIVE,
                    ),
                    ToolCapability(
                        name="bookworm_target_observation",
                        capability_class=CapabilityClass.PASSIVE,
                    ),
                    ToolCapability(
                        name="bookworm_poc_validation",
                        capability_class=CapabilityClass.ACTIVE,
                    ),
                ]
            )
        )
        self.scope = ScopePolicy(
            allowed_targets=(TargetRule(kind=TargetRuleKind.EXACT_HOST, value="127.0.0.1"),)
        )

    def close(self) -> None:
        self.db.close()

    def audit(self, action: str, details: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO audit(run_id, at, action, details) VALUES (?, ?, ?, ?)",
            (self.run_id, datetime.now(UTC).isoformat(), action, json.dumps(details)),
        )
        self.db.commit()

    def record_approval(self, gate: str, binding: str, approved: bool) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO approvals VALUES (?, ?, ?, ?, ?)",
            (self.run_id, gate, binding, int(approved), time() + 300),
        )
        self.db.commit()
        self.audit("operator_approval", {"gate": gate, "binding": binding, "approved": approved})

    def approved(self, gate: str, binding: str) -> bool:
        row = self.db.execute(
            "SELECT binding, approved, expires FROM approvals WHERE run_id=? AND gate=?",
            (self.run_id, gate),
        ).fetchone()
        return bool(row and row[0] == binding and row[1] == 1 and row[2] > time())

    def stopped(self) -> bool:
        return (self.directory / "STOP").exists()

    def get_path(
        self,
        capability: str,
        path: str,
        binding: str = "",
    ) -> HttpResult:
        """Perform one explicitly allowlisted local HTTP request."""

        allowed_paths = {
            "http_get": PUBLIC_PATH,
            "active_validation": TRAVERSAL_PATH,
        }

        expected_path = allowed_paths.get(
            capability,
        )

        if expected_path is None:
            raise PermissionError("Capability has no HTTP path mapping")

        if path != expected_path:
            raise PermissionError("Path is not allowlisted for capability")

        deadline = monotonic() + 8

        for attempt in range(
            1,
            MAX_ATTEMPTS + 1,
        ):
            if self.stopped():
                raise PermissionError("Emergency stop is active")

            if not self.approved(
                "investigation",
                SCOPE_BINDING,
            ):
                raise PermissionError("Investigation approval is missing or expired")

            consumed = int(
                self.db.execute(
                    "SELECT COUNT(*) FROM audit WHERE run_id=? AND action='execution_intent'",
                    (self.run_id,),
                ).fetchone()[0]
            )

            decision = self.engine.authorize(
                request=AuthorizationRequest(
                    tool_name=capability,
                    target=HOST,
                    human_approval_granted=(
                        self.approved(
                            "validation",
                            binding,
                        )
                    ),
                ),
                scope=self.scope,
                budget=ActionBudget(
                    limit=ACTION_LIMIT,
                    consumed=consumed,
                ),
                emergency_stop=EmergencyStop(
                    enabled=self.stopped(),
                ),
            )

            self.audit(
                "policy_decision",
                decision.model_dump(
                    mode="json",
                ),
            )

            if not decision.allowed:
                raise PermissionError(decision.code.value)

            if monotonic() >= deadline:
                raise TimeoutError("Tool deadline exceeded")

            self.audit(
                "execution_intent",
                {
                    "capability": capability,
                    "path": path,
                    "attempt": attempt,
                },
            )

            connection = http.client.HTTPConnection(
                HOST,
                PORT,
                timeout=3,
            )

            try:
                connection.request(
                    "GET",
                    path,
                )

                response = connection.getresponse()

                body = response.read().decode(
                    "utf-8",
                    errors="replace",
                )

                allowed_statuses = {200} if capability == "http_get" else {200, 403, 404}

                if response.status not in allowed_statuses:
                    raise ValueError(
                        f"Unexpected HTTP status {response.status}: no redirect followed"
                    )

                self.audit(
                    "execution_result",
                    {
                        "capability": capability,
                        "path": path,
                        "status": response.status,
                    },
                )

                return {
                    "status": response.status,
                    "body": body,
                }

            except (
                OSError,
                http.client.HTTPException,
            ) as exc:
                self.audit(
                    "execution_error",
                    {
                        "type": type(exc).__name__,
                        "attempt": attempt,
                    },
                )

                if attempt == MAX_ATTEMPTS:
                    raise

            finally:
                connection.close()

        raise RuntimeError("Unreachable retry state")

    def _authorize_php(
        self,
        capability: str,
        scope_binding: str,
        target_url: str,
        binding: str = "",
    ) -> None:
        if self.stopped():
            raise PermissionError("Emergency stop is active")
        if not self.approved("investigation", scope_binding):
            raise PermissionError("PHP investigation approval is missing or expired")

        consumed = int(
            self.db.execute(
                "SELECT COUNT(*) FROM audit WHERE run_id=? AND action='execution_intent'",
                (self.run_id,),
            ).fetchone()[0]
        )
        decision = self.engine.authorize(
            request=AuthorizationRequest(
                tool_name=capability,
                target=HOST,
                human_approval_granted=self.approved("validation", binding),
            ),
            scope=self.scope,
            budget=ActionBudget(limit=ACTION_LIMIT, consumed=consumed),
            emergency_stop=EmergencyStop(enabled=self.stopped()),
        )
        self.audit(
            "policy_decision",
            decision.model_dump(mode="json"),
        )
        if not decision.allowed:
            raise PermissionError(decision.code.value)
        self.audit(
            "execution_intent",
            {"capability": capability, "target": target_url},
        )

    def observe_php_target(self) -> None:
        """Inspect only the registered lab checkout after investigation approval."""
        self._authorize_php(
            "php_target_observation",
            PHP_SCOPE_BINDING,
            LAB_REF,
        )
        ready = lab_ready()
        self.audit(
            "execution_result",
            {
                "capability": "php_target_observation",
                "lab_ready": ready,
            },
        )
        if not ready:
            raise ValueError(f"Pinned differenctial lab is unavailable")

    def run_php_poc(self, binding: str) -> LabDifferentialResult:
        """Invoke one fixed local PoC run after bound validation approval."""
        self._authorize_php(
            "cozybear_poc_validation",
            PHP_SCOPE_BINDING,
            PHP_TARGET_URL,
            binding,
        )

        server = create_security_testing_server(
            execute_approved_lab=lambda: run_differential(stop_requested=self.stopped)
        )
        result = McpLabExecutor(server).run()
        self.audit(
            "execution_result",
            {
                "capability": "cozybear_poc_validation",
                "status": result.status,
                "reason": result.reason,
            },
        )
        return result

    def observe_bookworm_target(self) -> None:
        """Observe the fixed Bookworm page after investigation approval."""
        self._authorize_php(
            "bookworm_target_observation",
            BOOKWORM_SCOPE_BINDING,
            BOOKWORM_TARGET_URL,
        )
        status = get_php_bookworm_status()
        self.audit(
            "execution_resut",
            {
                "capability": "bookworm_target_observation",
                "status": status.status,
            },
        )
        if status.status != "available":
            raise ValueError(f"Bookworm target unavailable: {status.reason}")
        if not status.profile_match:
            raise ValueError("Bookworm target profile mismatch")

    def run_bookworm_poc(self, binding: str) -> PhpValidationResult:
        """Invoke the fixed Bookworm PoC after bound validation approval."""
        self._authorize_php(
            "bookworm_poc_validation",
            BOOKWORM_SCOPE_BINDING,
            BOOKWORM_TARGET_URL,
            binding,
        )
        result = run_php_validation(stop_requested=self.stopped)
        self.audit(
            "execution_result",
            {
                "capability": "bookworm_poc_validation",
                "status": result.status,
                "reason": result.reason,
            },
        )
        return result


def build_graph(
    runtime: Runtime, saver: SqliteSaver
) -> CompiledStateGraph[State, None, State, State]:
    def gate(state: State, kind: str, binding: str) -> State:
        scenario = state.get("scenario_id", "path_traversal")
        php = scenario in ("cozybear_php", "bookworm_php")

        if scenario == "cozybear_php" and kind == "investigation":
            operation = (
                f"Inspect pinned local three-container lab {PHP_POC_REVISION}; "
                f"compose sha256={COMPOSE_SHA256}"
            )
        elif scenario == "cozybear_php":
            operation = (
                f"Run the attacker against isolated vuln and fixed containers; "
                f"revision={PHP_POC_REVISION}; compose sha256={COMPOSE_SHA256}"
            )
        elif scenario == "bookworm_php" and kind == "investigation":
            operation = f"GET {BOOKWORM_TARGET_URL}; inspect the fixed Bookworm PHP profile"
        elif scenario == "bookworm_php":
            operation = (
                f"Run Bookworm PoC {BOOKWORM_POC_REVISION} against {BOOKWORM_TARGET_URL}; "
                f"command={BOOKWORM_COMMAND}; profile=bookworm; retries={BOOKWORM_RETRIES};"
                f"sha256={BOOKWORM_POC_SHA256}"
            )
        elif kind == "investigation":
            operation = (
                f"GET http://{HOST}:{PORT}"
                f"{PUBLIC_PATH}; "
                "passively inspect the public lab file endpoint"
            )
        else:
            operation = (
                f"GET http://{HOST}:{PORT}"
                f"{TRAVERSAL_PATH}; "
                "attempt one controlled path-traversal read "
                "inside the diposable lab"
            )

        interrupt(
            {
                "gate": kind,
                "binding": binding,
                "asset_id": PHP_ASSET_ID if php else ASSET_ID,
                "operation": operation,
                "proposal": state.get("proposal"),
            }
        )

        # Resume payload is not authorization: consult the operator-owned record.
        allowed = runtime.approved(kind, binding) and not runtime.stopped()
        return {"status": "approved" if allowed else "cancelled"}

    def scope_gate(state: State) -> State:
        scenario = state.get("scenario_id", "path_traversal")
        binding = (
            PHP_SCOPE_BINDING
            if scenario == "cozybear_php"
            else BOOKWORM_SCOPE_BINDING
            if scenario == "bookworm_php"
            else SCOPE_BINDING
        )
        return gate(state, "investigation", binding)

    def red(state: State) -> State:
        del state

        response = runtime.get_path(
            "http_get",
            PUBLIC_PATH,
        )

        if response["status"] != 200:
            raise ValueError("Public lab file was not readable")

        hypothesis = SecurityHypothesis(
            hypothesis_id=str(uuid4()),
            asset_id=ASSET_ID,
            kind=HypothesisKind.PATH_TRAVERSAL,
            rationale=(
                "The authorized file endpoint accepts a path "
                "component and returned the expected public file. "
                "A controlled active validation is required to "
                "determine whether the public-directory boundary "
                "can be escaped."
            ),
        )

        evidence = EvidenceRecord(
            evidence_id=str(uuid4()),
            asset_id=ASSET_ID,
            hypothesis_id=hypothesis.hypothesis_id,
            kind=(EvidenceKind.PASSIVE_HTTP_METADATA),
            source=(f"http://{HOST}:{PORT}{PUBLIC_PATH}"),
            summary=(
                "Authorized public file read succeeded. "
                "No traversal was attempted during passive "
                "evidence collection."
            ),
            collected_at=datetime.now(UTC),
        )

        proposal = propose_validation(
            hypothesis,
            (evidence,),
        )

        if proposal is None:
            raise ValueError("Evidence did not support a proposal")

        runtime.audit(
            "proposal_created",
            proposal.model_dump(
                mode="json",
            ),
        )

        return {
            "status": "proposed",
            "hypothesis": (
                hypothesis.model_dump(
                    mode="json",
                )
            ),
            "evidence": [
                evidence.model_dump(
                    mode="json",
                )
            ],
            "proposal": (
                proposal.model_dump(
                    mode="json",
                )
            ),
        }

    def php_red(state: State) -> State:
        runtime.observe_php_target()

        hypothesis = SecurityHypothesis(
            hypothesis_id=str(uuid4()),
            asset_id=PHP_ASSET_ID,
            kind=HypothesisKind.PHP_UPLOAD_PROGRESS_RCE,
            rationale=(
                "The authorized local PHP page is reachable. "
                "A separately approved PoC run is required to assess the CVE."
            ),
        )
        evidence = EvidenceRecord(
            evidence_id=str(uuid4()),
            asset_id=PHP_ASSET_ID,
            hypothesis_id=hypothesis.hypothesis_id,
            kind=EvidenceKind.PASSIVE_HTTP_METADATA,
            source=LAB_REF,
            summary="The pinned three-container lab checkout passed its source checks.",
            collected_at=datetime.now(UTC),
        )
        proposal = PhpValidationProposal(
            proposal_id=str(uuid4()),
            asset_id=PHP_ASSET_ID,
            hypothesis_id=hypothesis.hypothesis_id,
            validation_kind=ValidationKind.CHECK_PHP_UPLOAD_PROGRESS_RCE,
            requested_capability="cozybear_poc_validation",
            rationale=php_rationale(state),
            evidence_ids=(evidence.evidence_id,),
            target_url=LAB_REF,
            poc_revision=PHP_POC_REVISION,
            poc_sha256=PHP_POC_SHA256,
            command=PHP_COMMAND,
            retries=1,
        )
        runtime.audit("proposal_created", proposal.model_dump(mode="json"))
        return {
            "status": "proposed",
            "hypothesis": hypothesis.model_dump(mode="json"),
            "evidence": [evidence.model_dump(mode="json")],
            "proposal": proposal.model_dump(mode="json"),
        }

    def php_validate(state: State) -> State:
        proposal = PhpValidationProposal.model_validate(state["proposal"])
        hypothesis = SecurityHypothesis.model_validate(state["hypothesis"])
        evidence = [EvidenceRecord.model_validate(item) for item in state["evidence"]]

        if (
            proposal.asset_id != PHP_ASSET_ID
            or hypothesis.asset_id != PHP_ASSET_ID
            or hypothesis.kind is not HypothesisKind.PHP_UPLOAD_PROGRESS_RCE
            or proposal.requested_capability != "cozybear_poc_validation"
            or proposal.validation_kind is not ValidationKind.CHECK_PHP_UPLOAD_PROGRESS_RCE
            or proposal.hypothesis_id != hypothesis.hypothesis_id
            or proposal.evidence_ids != tuple(item.evidence_id for item in evidence)
            or proposal.target_url != LAB_REF
            or proposal.rationale != php_rationale(state)
            or proposal.poc_revision != PHP_POC_REVISION
            or proposal.poc_sha256 != PHP_POC_SHA256
            or proposal.command != PHP_COMMAND
            or proposal.retries != 1
            or any(
                item.asset_id != PHP_ASSET_ID or item.hypothesis_id != hypothesis.hypothesis_id
                for item in evidence
            )
        ):
            raise ValueError("PHP proposal/evidence binding rejected")

        result: LabDifferentialResult = runtime.run_php_poc(proposal_binding(proposal))
        asset = next(
            item for item in InventoryService().list_assets() if item.asset_id == PHP_ASSET_ID
        )
        assessment = BluePhpAgent().assess(
            asset=asset,
            exposure=demo_php_exposure(),
            result=result,
            profile=None,  # No trusted PHP-profile adapter exists yet.
        )
        runtime.audit("blue_php_assessment", assessment.model_dump(mode="json"))
        active = EvidenceRecord(
            evidence_id=str(uuid4()),
            asset_id=PHP_ASSET_ID,
            hypothesis_id=hypothesis.hypothesis_id,
            kind=EvidenceKind.ACTIVE_VALIDATION,
            source=LAB_REF,
            summary=(
                f"{assessment.summary} "
                f"Lab proof={result.proof or 'none'}; "
                f"output sha256={result.output_sha256 or 'unavailable'}."
            ),
            collected_at=datetime.now(UTC),
        )
        all_evidence = [*evidence, active]
        state_update: State = {
            "status": "completed" if result.status == "success" else "inconclusive",
            "evidence": [item.model_dump(mode="json") for item in all_evidence],
            "blue_assessment": assessment.model_dump(mode="json"),
        }

        if result.status == "unavailable":
            state_update["status"] = "failed"
            state_update["error"] = result.reason
        elif result.status == "failed":
            state_update["error"] = f"PoC produced no proof: {result.reason}"
        else:
            finding = Finding(
                investigation_id=UUID(runtime.run_id),
                title="CVE-2026-109618 reproduced in the isolated PHP lab",
                description=assessment.summary,
                status=FindingStatus.CANDIDATE,
                evidence_ids=tuple(UUID(item.evidence_id) for item in all_evidence),
            )
            runtime.audit("finding_created", finding.model_dump(mode="json"))
            state_update["finding"] = finding.model_dump(mode="json")

        return state_update

    def bookworm_red(state: State) -> State:
        del state
        runtime.observe_bookworm_target()

        hypothesis = SecurityHypothesis(
            hypothesis_id=str(uuid4()),
            asset_id=PHP_ASSET_ID,
            kind=HypothesisKind.PHP_UPLOAD_PROGRESS_RCE,
            rationale=(
                "The authorized Bookworm PHP profile is reachable. "
                "A separately approved PoC run is required to assess the CVE."
            ),
        )
        evidence = EvidenceRecord(
            evidence_id=str(uuid4()),
            asset_id=PHP_ASSET_ID,
            hypothesis_id=hypothesis.hypothesis_id,
            kind=EvidenceKind.PASSIVE_HTTP_METADATA,
            source=BOOKWORM_TARGET_URL,
            summary="The fixed local Bookworm PHP profile matched its expected runtime.",
            collected_at=datetime.now(UTC),
        )
        proposal = BookwormValidationProposal(
            proposal_id=str(uuid4()),
            asset_id=PHP_ASSET_ID,
            hypothesis_id=hypothesis.hypothesis_id,
            validation_kind=ValidationKind.CHECK_PHP_UPLOAD_PROGRESS_RCE,
            requested_capability="bookworm_poc_validation",
            rationale="Run the pinned Bookworm PoC once against the fixed local PHP target.",
            evidence_ids=(evidence.evidence_id,),
            target_url=BOOKWORM_TARGET_URL,
            poc_revision=BOOKWORM_POC_REVISION,
            poc_sha256=BOOKWORM_POC_SHA256,
            command=BOOKWORM_COMMAND,
            retries=BOOKWORM_RETRIES,
        )
        runtime.audit("proposal_created", proposal.model_dump(mode="json"))
        return {
            "status": "proposed",
            "hypothesis": hypothesis.model_dump(mode="json"),
            "evidence": [evidence.model_dump(mode="json")],
            "proposal": proposal.model_dump(mode="json"),
        }

    def bookworm_validate(state: State) -> State:
        proposal = BookwormValidationProposal.model_validate(state["proposal"])
        hypothesis = SecurityHypothesis.model_validate(state["hypothesis"])
        evidence = [EvidenceRecord.model_validate(item) for item in state["evidence"]]

        if (
            proposal.asset_id != PHP_ASSET_ID
            or hypothesis.asset_id != PHP_ASSET_ID
            or hypothesis.kind is not HypothesisKind.PHP_UPLOAD_PROGRESS_RCE
            or proposal.requested_capability != "bookworm_poc_validation"
            or proposal.validation_kind is not ValidationKind.CHECK_PHP_UPLOAD_PROGRESS_RCE
            or proposal.hypothesis_id != hypothesis.hypothesis_id
            or proposal.evidence_ids != tuple(item.evidence_id for item in evidence)
            or proposal.target_url != BOOKWORM_TARGET_URL
            or proposal.poc_revision != BOOKWORM_POC_REVISION
            or proposal.poc_sha256 != BOOKWORM_POC_SHA256
            or proposal.command != BOOKWORM_COMMAND
            or proposal.retries != BOOKWORM_RETRIES
            or proposal.timeout_seconds != BOOKWORM_TIMEOUT
            or any(
                item.asset_id != PHP_ASSET_ID or item.hypothesis_id != hypothesis.hypothesis_id
                for item in evidence
            )
        ):
            raise ValueError("Bookworm proposal/evidence binding rejected")

        result = runtime.run_bookworm_poc(proposal_binding(proposal))
        active = EvidenceRecord(
            evidence_id=str(uuid4()),
            asset_id=PHP_ASSET_ID,
            hypothesis_id=hypothesis.hypothesis_id,
            kind=EvidenceKind.ACTIVE_VALIDATION,
            source=BOOKWORM_TARGET_URL,
            summary=f"Approved Bookworm run: {result.status} ({result.reason}).",
            collected_at=datetime.now(UTC),
        )
        all_evidence = [*evidence, active]
        state_update: State = {
            "status": "completed" if result.status == "success" else "inconclusive",
            "evidence": [item.model_dump(mode="json") for item in all_evidence],
        }

        if result.status == "unavailable":
            state_update["status"] = "failed"
            state_update["error"] = result.reason
        elif result.status == "failed":
            state_update["error"] = f"PoC produced no proof: {result.reason}"
        else:
            finding = Finding(
                investigation_id=UUID(runtime.run_id),
                title="CVE-2026-109618 reproduced by the Bookworm PoC in the local PHP lab",
                description=("The approved pinned Bookworm PoC produced the expected local proof."),
                status=FindingStatus.CONFIRMED,
                evidence_ids=tuple(UUID(item.evidence_id) for item in all_evidence),
            )
            runtime.audit("finding_created", finding.model_dump(mode="json"))
            state_update["finding"] = finding.model_dump(mode="json")

        return state_update

    def validation_gate(state: State) -> State:
        proposal_type = (
            BookwormValidationProposal
            if state.get("scenario_id") == "bookworm_php"
            else PhpValidationProposal
            if state.get("scenario_id") == "cozybear_php"
            else ValidationProposal
        )
        proposal = proposal_type.model_validate(state["proposal"])
        return gate(state, "validation", proposal_binding(proposal))

    def validate(state: State) -> State:
        proposal = ValidationProposal.model_validate(state["proposal"])

        hypothesis = SecurityHypothesis.model_validate(state["hypothesis"])

        evidence = [EvidenceRecord.model_validate(item) for item in state["evidence"]]

        if (
            proposal.asset_id != ASSET_ID
            or hypothesis.asset_id != ASSET_ID
            or proposal.requested_capability != "active_validation"
            or proposal.validation_kind is not ValidationKind.CHECK_PATH_TRAVERSAL
            or proposal.hypothesis_id != hypothesis.hypothesis_id
            or proposal.evidence_ids != tuple(item.evidence_id for item in evidence)
            or any(
                (item.asset_id != ASSET_ID or item.hypothesis_id != hypothesis.hypothesis_id)
                for item in evidence
            )
        ):
            raise ValueError("Proposal/evidence binding rejected")

        response = runtime.get_path(
            "active_validation",
            TRAVERSAL_PATH,
            proposal_binding(proposal),
        )

        traversal_succeeded = response["status"] == 200 and PROOF_MARKER in response["body"]

        active = EvidenceRecord(
            evidence_id=str(uuid4()),
            asset_id=ASSET_ID,
            hypothesis_id=hypothesis.hypothesis_id,
            kind=EvidenceKind.ACTIVE_VALIDATION,
            source=(f"http://{HOST}:{PORT}{TRAVERSAL_PATH}"),
            summary=(
                "Approved path-traversal validation:"
                f"status={response['status']}; "
                "private proof observed="
                f"{traversal_succeeded}"
            ),
            collected_at=datetime.now(UTC),
        )

        finding = Finding(
            investigation_id=UUID(runtime.run_id),
            title=(
                "Path traversal allows read outside "
                "read the private proof outside the intended "
                "public directory."
            ),
            description=(
                "The approved local traversal validation "
                "read the private proof outside the intended "
                "public directory."
                if traversal_succeeded
                else (
                    "The approved traversal request did not "
                    "return the private proof. The diectory "
                    "boundary prevented reproduction."
                )
            ),
            status=(FindingStatus.CONFIRMED if traversal_succeeded else FindingStatus.REJECTED),
            evidence_ids=tuple(
                UUID(item.evidence_id)
                for item in [
                    *evidence,
                    active,
                ]
            ),
        )

        runtime.audit(
            "finding_created",
            finding.model_dump(
                mode="json",
            ),
        )

        return {
            "status": "completed",
            "finding": finding.model_dump(
                mode="json",
            ),
            "evidence": [
                item.model_dump(
                    mode="json",
                )
                for item in [
                    *evidence,
                    active,
                ]
            ],
        }

    def guarded(node: Callable[[State], State], state: State) -> State:
        try:
            return node(state)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            runtime.audit("workflow_failed", {"type": type(exc).__name__, "message": str(exc)})
            return {"status": "failed", "error": str(exc)}

    def red_node(state: State) -> State:
        return guarded(red, state)

    def validate_node(state: State) -> State:
        return guarded(validate, state)

    def php_red_node(state: State) -> State:
        return guarded(php_red, state)

    def php_validate_node(state: State) -> State:
        return guarded(php_validate, state)

    def bookworm_red_node(state: State) -> State:
        return guarded(bookworm_red, state)

    def bookworm_validate_node(state: State) -> State:
        return guarded(bookworm_validate, state)

    graph = StateGraph[State, None, State, State](State)
    graph.add_node("scope_gate", scope_gate)
    graph.add_node("red", red_node)
    graph.add_node("validation_gate", validation_gate)
    graph.add_node("validate", validate_node)
    graph.add_node("php_red", php_red_node)
    graph.add_node("php_validate", php_validate_node)
    graph.add_node("bookworm_red", bookworm_red_node)
    graph.add_node("bookworm_validate", bookworm_validate_node)
    graph.add_edge(START, "scope_gate")
    graph.add_conditional_edges(
        "scope_gate",
        lambda s: (
            (
                "php_red"
                if s.get("scenario_id") == "cozybear_php"
                else "bookworm_red"
                if s.get("scenario_id") == "bookworm_php"
                else "red"
            )
            if s["status"] == "approved"
            else END
        ),
    )
    graph.add_conditional_edges(
        "red",
        lambda s: "validation_gate" if s["status"] == "proposed" else END,
    )
    graph.add_conditional_edges(
        "php_red",
        lambda s: "validation_gate" if s["status"] == "proposed" else END,
    )

    graph.add_conditional_edges(
        "bookworm_red",
        lambda s: "validation_gate" if s["status"] == "proposed" else END,
    )

    graph.add_conditional_edges(
        "validation_gate",
        lambda s: (
            (
                "php_validate"
                if s.get("scenario_id") == "cozybear_php"
                else "bookworm_validate"
                if s.get("scenario_id") == "bookworm_php"
                else "validate"
            )
            if s["status"] == "approved"
            else END
        ),
    )
    graph.add_edge("validate", END)
    graph.add_edge("php_validate", END)
    graph.add_edge("bookworm_validate", END)
    return graph.compile(checkpointer=saver)
