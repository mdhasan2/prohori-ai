# PHP PoC discovery and applicability walkthrough

## Purpose
Demonstrate the Red Agent’s live repository discovery, server-side candidate registration, human approval gates, isolated vulnerable/fixed differential lab, Blue Agent assessment, evidence creation, and automatic completion.
## Demo scope
| Item | Value |
| --- | --- |
| Inventory asset | `demo-php-app` |
| CVE | `CVE-2026-109618` |
| Registered candidate | `cozybear-dev/cve-2026-109618` |
| Pinned revision | `6f4b4190d773c9a50330002ef54a1efaf9bc47e5` |
| Lab services | `vuln`, `fixed`, `attacker` |
| Vulnerable PHP | `8.4.26` |
| Fixed PHP | `8.4.27` |
| Expected lab status | `confirmed` |
| Expected asset status | `unverified` |
| Expected workflow status | `completed` |

## Prepare the pinned differential lab
From the repository root:
```
git submodule update --init --recursive

git -C labs/CVE-2026-109618/cozybear-differential \
  rev-parse HEAD

git -C labs/CVE-2026-109618/cozybear-differential \
  status --porcelain
```
Expected revision:
```
6f4b4190d773c9a50330002ef54a1efaf9bc47e5
```
The status command should produce no output.

## Optional pre-demo lab rehearsal

```
cd labs/CVE-2026-109618/cozybear-differential

docker compose \
  -p prohori-cozybear-differential \
  up \
  --build \
  --abort-on-container-exit \
  --exit-code-from attacker
```
Note: Ensure to use defafult docker binary by appending BUILDX_BUILDER=default with the previous command.

Expected final output:
```
Vulnerable proof (/out/p in the 8.4.26 worker):
   uid=33(www-data) gid=33(www-data) groups=33(www-data)

RESULT: CONFIRMED
  PHP 8.4.26: unauthenticated code execution as www-data
  PHP 8.4.27: no code execution; target still healthy
```

Clean up the rehearsal:
```
docker compose \
  -p prohori-cozybear-differential \
  down -v

cd ../../..
```
During the Prohori AI workflow, the Security Testing MCP starts this same fixed Compose project and performs cleanup automatically.

## Start Prohori AI
### Terminal 1
```PROHORI_CVE_2026_109618_COZYBEAR_ENABLED=1 \
uv run uvicorn prohori_ai.interfaces.api:app \
  --host 127.0.0.1 \
  --port 8000 \
  --workers 1
```
Verify the API:
```
curl -s http://127.0.0.1:8000/api/health
```
Expected output:
```
{
  "status": "ok",
  "access_mode": "local_only",
  "identity_mode": "unconfigured"
}
```

### Terminal 2
```
cd frontend
npm ci
npm run dev
```
Open:
```
http://127.0.0.1:5173
```
## Application walkthrough
### 1. Review the synthetic PHP asset
Click Discover in the left rail.

Click Load lab inventory.

Locate:
```
Demo PHP application
Asset ID: demo-php-app
Type: Application
Owner team: Demo Application Team
Environment: Lab
Verification: unverified
```
### 2. Discover PoC candidates
Click Investigate in the left rail.

In Red Agent · PoC discovery, click Find PoC candidates.

Expected progress:
```
Searching public repository metadata...
```
Expected result structure:
```
<candidate count> candidates for CVE-2026-109618.
Coverage: Configured search completed
Captured: <timestamp>
Search payload SHA-256: <64-character digest>
```
The candidate count and coverage can vary because this is a live GitHub repository search.

Locate:
```
cozybear-dev/cve-2026-109618 · Review required
```
The registered candidate has a **Propose local lab** validation button.

The adjacent **Check Cozybear readiness and target** control belongs to the separate port 18083 single-target fixture. The differential walkthrough begins in **Red Agent · PoC discovery**.
### 3. Select the registered candidate
Click **Propose local lab validation** beside:
cozybear-dev/cve-2026-109618

The frontend sends the proposal ID and discovery snapshot digest to the backend. The backend reruns the bounded search and verifies the registered asset, CVE, repository, revision, and Compose digest.

Expected output:
```
Run: <generated UUID>
Status: awaiting_approval
Target: Isolated Cozybear vuln/fixed lab; inventory applicability unverified
Check: Not identified in this run
```
The approval panel displays:
```
Investigation approval
Asset: demo-php-app

Inspect pinned local three-container lab
6f4b4190d773c9a50330002ef54a1efaf9bc47e5
...
```
The audit timeline includes:
```
discovery_selection
```
### 4. Approve the investigation
Click Approve investigation.

Prohori AI verifies:
- The submodule is at the registered commit.
- The submodule working tree is clean.
- The Compose file and attacker files match their registered SHA-256 values.
- Git and Docker are available.
- The emergency stop is inactive.

Expected output:
```
Status: awaiting_approval
Check: PHP upload progress RCE
```
Passive evidence contains:
```
The pinned three-container lab checkout passed its source checks.
```
The validation approval panel displays:
```
Validation approval
Asset: demo-php-app

Run the attacker against isolated vuln and fixed containers;
revision=6f4b4190d773c9a50330002ef54a1efaf9bc47e5
```
Expand **Validation proposal**.

Expected proposal fields include:
```
{
  "asset_id": "demo-php-app",
  "requested_capability": "cozybear_poc_validation",
  "target_url": "lab://CVE-2026-109618/cozybear-differential",
  "poc_revision": "6f4b4190d773c9a50330002ef54a1efaf9bc47e5",
  "command": "docker compose up --build --abort-on-container-exit --exit-code-from attacker",
  "retries": 1
}
```
5. Approve differential validation
Click **Approve validation**.

The UI displays:
```
Processing...
```
The backend runs:
```
docker compose -p prohori-cozybear-differential \
  up --build \
  --abort-on-container-exit \
  --exit-code-from attacker
```
The backend then runs:
```
docker compose -p prohori-cozybear-differential down -v
```
Expected final UI output:
```
Status: completed
Check: PHP upload progress RCE
```
Under **Lab and asset assessment**:
```
Lab: confirmed
Inventory asset: unverified

The isolated lab reproduced the CVE. This synthetic inventory
asset lacks verified PHP and configuration evidence.
```
Expected finding:
```
{
  "title": "CVE-2026-109618 reproduced in the isolated PHP lab",
  "status": "candidate"
}
```

The active evidence includes:
```
Lab proof=uid=33(www-data) gid=33(www-data)
output sha256=<64-character digest>
```
The audit timeline should include:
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
The validation approval advances the run directly to completed.

## Command-line API walkthrough
The Python CLI currently exposes the path-traversal workflow. Use the local operator API for the PHP command-line walkthrough.

This sequence requires jq.

Set the API address:
```
PROHORI_API=http://127.0.0.1:8000/api
```
### 1. Retrieve the discovery snapshot
```
review_json=$(curl -fsS \
  "$PROHORI_API/red/poc-candidates")

printf '%s\n' "$review_json" |
  jq '{
    cve: .exposure.cve_id,
    candidates: [.proposals[].candidate.repository],
    search_complete,
    snapshot_sha256
  }'
```
Expected structure:
```
{
  "cve": "CVE-2026-109618",
  "candidates": [
    "cozybear-dev/cve-2026-109618"
  ],
  "search_complete": true,
  "snapshot_sha256": "<64-character digest>"
}
```
Additional repositories may appear in candidates.
### 2. Extract the registered proposal
```
proposal_id=$(printf '%s\n' "$review_json" |
  jq -r '
    .proposals[]
    | select(
        .candidate.repository ==
        "cozybear-dev/cve-2026-109618"
      )
    | .proposal_id
  ')

snapshot_sha256=$(printf '%s\n' "$review_json" |
  jq -r '.snapshot_sha256')
```
Verify both values:
```
printf 'proposal_id=%s\nsnapshot_sha256=%s\n' \
  "$proposal_id" \
  "$snapshot_sha256"
```
### 3. Create the registered run
```
selection_json=$(jq -n \
  --arg proposal_id "$proposal_id" \
  --arg snapshot_sha256 "$snapshot_sha256" \
  '{
    proposal_id: $proposal_id,
    snapshot_sha256: $snapshot_sha256
  }')

run_json=$(curl -fsS \
  -X POST \
  -H 'Content-Type: application/json' \
  --data "$selection_json" \
  "$PROHORI_API/red/poc-candidates/run")

printf '%s\n' "$run_json" |
  jq '{
    run_id,
    status,
    pending_gate: .pending_approval.gate,
    asset: .pending_approval.asset_id,
    repository: .state.discovery_selection.repository
  }'
```
Expected output:
```
{
  "run_id": "<UUID>",
  "status": "awaiting_approval",
  "pending_gate": "investigation",
  "asset": "demo-php-app",
  "repository": "cozybear-dev/cve-2026-109618"
}
```
Save the run information:
```
run_id=$(printf '%s\n' "$run_json" | jq -r '.run_id')

binding=$(printf '%s\n' "$run_json" |
  jq -r '.pending_approval.binding')
```
### 4. Approve investigation
```
decision_json=$(jq -n \
  --arg binding "$binding" \
  '{
    expected_gate: "investigation",
    expected_binding: $binding,
    approved: true
  }')

run_json=$(curl -fsS \
  -X POST \
  -H 'Content-Type: application/json' \
  --data "$decision_json" \
  "$PROHORI_API/runs/$run_id/decision")

printf '%s\n' "$run_json" |
  jq '{
    status,
    pending_gate: .pending_approval.gate,
    check: .state.hypothesis.kind,
    capability: .state.proposal.requested_capability
  }'
```
Expected output:
```
{
  "status": "awaiting_approval",
  "pending_gate": "validation",
  "check": "php_upload_progress_rce",
  "capability": "cozybear_poc_validation"
}
```
Save the validation binding:
```
binding=$(printf '%s\n' "$run_json" |
  jq -r '.pending_approval.binding')
```
### 5. Approve validation
```
decision_json=$(jq -n \
  --arg binding "$binding" \
  '{
    expected_gate: "validation",
    expected_binding: $binding,
    approved: true
  }')

run_json=$(curl -fsS \
  -X POST \
  -H 'Content-Type: application/json' \
  --data "$decision_json" \
  "$PROHORI_API/runs/$run_id/decision")
```
The request remains open while Docker builds and executes the differential lab.

Display the final result:
```
printf '%s\n' "$run_json" |
  jq '{
    status,
    lab_status: .state.blue_assessment.lab_status,
    asset_status: .state.blue_assessment.asset_status,
    finding_title: .state.finding.title,
    finding_status: .state.finding.status
  }'
```
Expected output:
```
{
  "status": "completed",
  "lab_status": "confirmed",
  "asset_status": "unverified",
  "finding_title": "CVE-2026-109618 reproduced in the isolated PHP lab",
  "finding_status": "candidate"
}
```
### 6. Display the audit trail
```
curl -fsS \
  "$PROHORI_API/runs/$run_id/audit" |
  jq -r '.[].action'
```
Expected sequence:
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

### 7. Confirm automatic cleanup
```
docker compose \
  -p prohori-cozybear-differential \
  -f labs/CVE-2026-109618/cozybear-differential/compose.yaml \
  ps -a
```
Expected result:
```
NAME      IMAGE     COMMAND   SERVICE   CREATED   STATUS   PORTS
```
No lab containers should remain.