# Follow The Request

The current application uses one scenario-driven LangGraph in src/prohori_ai/application/local_workflow.py. The graph serving the UI and CLI is separate from the preliminary graph under src/prohori_ai/orchestration/.

## Overall request flow
```mermaid
flowchart TD
    UI["React UI or CLI"] --> API["FastAPI"]
    API --> Service["LocalWorkflowService"]
    Service --> Graph["LangGraph workflow"]
    Graph --> Runtime["Policy and controlled tools"]
    Runtime --> Evidence["Evidence, finding, and audit"]
```
The API starts or resumes the graph. LangGraph manages state, approval interrupts, branching, and checkpoints. The trusted runtime handles authorization and tool execution.
## Live LangGraph structure

```mermaid
flowchart TD
    Start["START"] --> Scope["Investigation approval"]
    Scope --> Route{"Scenario"}
    Route -->|Path traversal| PathRed["Path Red Agent"]
    Route -->|Cozybear PHP| PhpRed["PHP Red Agent"]
    Route -->|Bookworm PHP| BookwormRed["Bookworm Red Agent"]
    PathRed --> Validation["Validation approval"]
    PhpRed --> Validation
    BookwormRed --> Validation
    Validation --> Execute{"Scenario executor"}
    Execute --> PathValidate["Path validation"]
    Execute --> PhpValidate["Differential PHP validation"]
    Execute --> BookwormValidate["Bookworm validation"]
    PathValidate --> End["END"]
    PhpValidate --> End
    BookwormValidate --> End
```

The graph nodes are:
```
scope_gate
red
php_red
bookworm_red
validation_gate
validate
php_validate
bookworm_validate
```
## State passed through LangGraph
The workflow state can contain:

```python
class State(TypedDict, total=False):
    status: str
    scenario_id: ScenarioId
    hypothesis: dict[str, Any]
    proposal: dict[str, Any]
    evidence: list[dict[str, Any]]
    finding: dict[str, Any]
    error: str
    discovery_selection: dict[str, str]
    blue_assessment: dict[str, Any]
```

The scenario ID chooses the graph branch:
```
path_traversal
cozybear_php
bookworm_php
```

## How approval interrupts work
The graph calls LangGraph’s `interrupt()` inside the approval gates.

The interrupt sent to the UI contains:
```json
{
  "gate": "investigation",
  "binding": "<scope or proposal binding>",
  "asset_id": "lab-api",
  "operation": "<exact proposed operation>",
  "proposal": null
}
```

LangGraph saves the checkpoint and stops before execution.

The UI displays:
```
Investigation approval
Approve investigation
Reject investigation
```
When the operator approves, the application records the decision in the trusted operator database and resumes LangGraph with:
```python
Command(resume="operator_recorded")
```

That resume value does not grant authorization. The graph independently checks:
```python
runtime.approved(gate, binding)
```

It also checks:
```python
not runtime.stopped()
```

This prevents a browser request or graph resume payload from approving itself.
## Path-traversal graph flow
```mermaid
flowchart TD
    Create["Create run"] --> Investigation["Investigation interrupt"]
    Investigation --> Passive["Read public file"]
    Passive --> Proposal["Create traversal proposal"]
    Proposal --> Approval["Validation interrupt"]
    Approval --> Validation["Controlled traversal request"]
    Validation --> Result["Evidence and finding"]
    Result --> Complete["completed"]
```
### 1. Create the run
The UI’s **New investigation** button sends:
```
POST /api/runs
```
with:
```json
{
  "scenario_id": "path_traversal"
}
```
Initial graph state:
```json
{
  "status": "created",
  "scenario_id": "path_traversal"
}
```
### 2. Investigation gate
The graph enters `scope_gate`.

It interrupts with the exact operation:
```
GET http://127.0.0.1:18080/files/readme.txt;
passively inspect the public lab file endpoint
```
The binding includes the approved asset, host, port, HTTP method, public path, and validation path.
### 3. Path Red Agent node
After approval, the graph routes to `red`.

The node performs the allowlisted passive request:
```
GET /files/readme.txt
```
It creates:
- A path_traversal hypothesis
- One passive evidence record
- A validation proposal

The state becomes:
```json
{
  "status": "proposed",
  "hypothesis": {
    "asset_id": "lab-api",
    "kind": "path_traversal"
  },
  "evidence": [
    {
      "kind": "passive_http_metadata"
    }
  ],
  "proposal": {
    "requested_capability": "active_validation"
  }
}
```
### 4. Validation gate
The graph moves to `validation_gate`.

The proposal is serialized and hashed:

```python
binding = sha256(
    json.dumps(
        proposal,
        sort_keys=True,
    ).encode()
).hexdigest()
```

The validation approval is bound to that exact proposal.

The interrupt shows:
```
GET http://127.0.0.1:18080/files/../private/proof.txt;
attempt one controlled path-traversal read inside the disposable lab
```
### 5. Path validation node
After approval, the graph routes to `validate`.

The runtime verifies:
- The asset is lab-api
- The hypothesis is path traversal
- The requested capability is active_validation
- The proposal references the collected evidence
- The approval binding matches the proposal hash
- The target and path are allowlisted
- The action budget permits execution
- The emergency stop is inactive
It then requests:
```
GET /files/../private/proof.txt
```
### 6. Final path result
If the response is 200 and contains:
```
PROHORI_PATH_TRAVERSAL_PROOF
```
the finding becomes:
```json
{
  "status": "confirmed"
}
```
If the target returns 403 or 404, the finding becomes:

```json
{
  "status": "rejected"
}
```
Both outcomes end with:
```json
{
  "status": "completed"
}
```

## PHP discovery before LangGraph
PoC discovery happens before the LangGraph run is created.
```mermaid
flowchart TD
    Search["Find PoC candidates"] --> MCP["PoC Catalog MCP"]
    MCP --> Snapshot["Discovery snapshot"]
    Snapshot --> Select["Select Cozybear candidate"]
    Select --> Verify["Server revalidates selection"]
    Verify --> Run["Create cozybear_php run"]
```

The Red Agent searches repository metadata and creates review proposals. It does not execute the candidate during discovery.

When the operator clicks **Propose local lab validation**, the frontend submits:
```json
{
  "proposal_id": "<proposal digest>",
  "snapshot_sha256": "<discovery snapshot digest>"
}
```

The backend reruns the bounded search and verifies:
```
Asset: demo-php-app
CVE: CVE-2026-109618
Repository: cozybear-dev/cve-2026-109618
Lab revision: 6f4b4190d773c9a50330002ef54a1efaf9bc47e5
```
It then creates a LangGraph run with:
```
{
  "status": "created",
  "scenario_id": "cozybear_php",
  "discovery_selection": {
    "asset_id": "demo-php-app",
    "cve_id": "CVE-2026-109618",
    "repository": "cozybear-dev/cve-2026-109618"
  }
}
```
## Cozybear PHP LangGraph flow
```mermaid
flowchart TD
    Create["Create PHP run"] --> Investigation["Investigation interrupt"]
    Investigation --> Inspect["Verify pinned lab"]
    Inspect --> Proposal["Create differential proposal"]
    Proposal --> Approval["Validation interrupt"]
    Approval --> Execute["Security Testing MCP"]
    Execute --> Assess["Blue Agent assessment"]
    Assess --> Complete["completed"]
```

### 1. PHP investigation gate
The `scope_gate` uses the PHP scope binding:
```
demo-php-app
local-compose
pinned PoC revision
Compose SHA-256
PoC SHA-256
```
The UI displays:
```
Investigation approval
Asset: demo-php-app
```
The requested operation is:
```
Inspect pinned local three-container lab
6f4b4190d773c9a50330002ef54a1efaf9bc47e5
```
### 2. PHP Red Agent node
After investigation approval, the graph routes to `php_red`.

This node calls:
```
runtime.observe_php_target()
```

The runtime checks:
- The feature switch is enabled
- Git is available
- Docker is available
- The submodule exists
- The submodule is at the pinned revision
- The submodule working tree is clean
- The registered files match their SHA-256 values

The node creates:
- A `php_upload_progress_rce` hypothesis
- Passive evidence for the pinned lab checkout
- A `PhpValidationProposal`
The proposal contains:
```json
{
  "asset_id": "demo-php-app",
  "requested_capability": "cozybear_poc_validation",
  "target_url": "lab://CVE-2026-109618/cozybear-differential",
  "poc_revision": "6f4b4190d773c9a50330002ef54a1efaf9bc47e5",
  "command": "docker compose up --build --abort-on-container-exit --exit-code-from attacker",
  "retries": 1
}
```
### 3. PHP validation gate
The graph moves to `validation_gate`.

The complete PHP proposal is hashed. The validation approval is bound to that digest.

The approval operation shown to the user is:
```
Run the attacker against isolated vuln and fixed containers
```
### 4. PHP validation node
After approval, the graph routes to `php_validate`.

The node validates the relationships among:
- Asset
- Hypothesis
- Evidence
- CVE
- Repository selection
- PoC revision
- PoC SHA-256
- Compose SHA-256
- Capability
- Command
- Retry count
It then invokes:
```
runtime.run_php_poc(proposal_binding(proposal))
```

### MCP execution inside the graph
The runtime creates the **Security Testing MCP" server:
```python
server = create_security_testing_server(
    execute_approved_lab=lambda: run_differential(
        stop_requested=runtime.stopped
    )
)
```

It calls that server through:
```
McpLabExecutor(server).run()
```

The MCP tool has no user-supplied target or command. It runs one registered lab.

The lab executor performs:
```
docker compose \
  -p prohori-cozybear-differential \
  up \
  --build \
  --abort-on-container-exit \
  --exit-code-from attacker
```
It always attempts cleanup:
```
docker compose \
  -p prohori-cozybear-differential \
  down -v
```
### Blue Agent inside the PHP graph
The differential result returns to `php_validate`.


The Blue Agent evaluates:
```
Vulnerable proof observed
Fixed proof absent
Fixed target healthy
```

When all three conditions are true:
```json
{
  "lab_status": "confirmed"
}
```
The asset assessment remains:
```
{
  "asset_status": "unverified"
}
```
The current workflow has no trusted PHP-profile adapter for demo-php-app.

The final assessment states:
```
The isolated lab reproduced the CVE. This synthetic inventory
asset lacks verified PHP and configuration evidence.
```
The graph records active evidence and creates:
```json
{
  "title": "CVE-2026-109618 reproduced in the isolated PHP lab",
  "status": "candidate"
}
```
Final state:
```
{
  "status": "completed",
  "blue_assessment": {
    "lab_status": "confirmed",
    "asset_status": "unverified"
  }
}
```
#### Failure branches
The PHP validation node can end in three states:
| Lab result | Workflow status | Result |
| --- | --- | --- |
| `success` | `completed` | Candidate finding created |
| `failed` | `inconclusive` | Evidence recorded with an error |
| `unavailable` | `failed` | Configuration or execution error recorded |


Examples include:
```
differential_lab_not_configured
differential_lab_already_running
emergency_stop_active
lab_launch_failed
lab_timeout
lab_cleanup_failed
lab_differential_inconclusive
```
### Emergency-stop flow

```mermaid
flowchart TD
    Stop["Emergency stop"] --> Flag["Create .prohori-cli/STOP"]
    Flag --> Gates["Block approvals and tools"]
    Flag --> Executor["Signal running PHP executor"]
    Executor --> Cleanup["Terminate and clean lab"]
    Gates --> Clear["Operator clears STOP"]
    Cleanup --> Clear
    Clear --> Resume{"Saved state"}
    Resume -->|Pending approval| Continue["Resume run"]
    Resume -->|Failed or interrupted| New["Create new run"]
```
Every important execution path checks:
```Python
runtime.stopped()
```

The PHP differential executor checks it repeatedly while Compose is running.
#### Persistence and audit
The API uses:
```
.prohori-cli/checkpoint.sqlite
```
for LangGraph checkpoints.

It uses:
```
.prohori-cli/operator.sqlite
```
for approvals and audit events.

The standalone CLI uses:
```
.prohori-cli/checkpoints.sqlite
```
with an additional `s`.

The API and CLI therefore use separate LangGraph checkpoint databases.

Typical audit order:
```
discovery_selection
operator_approval
policy_decision
execution_intent
execution_result
proposal_created
operator_approval
policy_decision
execution_intent
execution_result
blue_php_assessment
finding_created
```
### Important implementation distinction
The workflow currently used by the frontend and FastAPI is:
```
src/prohori_ai/application/local_workflow.py
```
The files under:
```
src/prohori_ai/orchestration/
```
contain a smaller preliminary supervisor graph. That graph is currently outside the UI/API execution path.