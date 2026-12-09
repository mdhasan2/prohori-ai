## Path traversal walkthrough
### Purpose
Demonstrate how Prohori AI investigates a synthetic file-serving API, collects passive evidence, requests separately bound validation approval, and records either a confirmed or rejected path-traversal finding.
### Demo scope

| Item | Value |
| --- | --- |
| Asset | `lab-api` |
| Scenario | `path_traversal` |
| Public request | `GET /files/readme.txt` |
| Controlled validation | `GET /files/../private/proof.txt` |
| Target | `127.0.0.1:18080` |
| Expected vulnerable finding | `confirmed` |
| Expected remediated finding | `rejected` |

## Start the vulnerable lab
From the repository root:
```
cd labs/path_traversal

LAB_MODE=vulnerable docker compose up --build -d

curl -s http://127.0.0.1:18080/health
```

Expected output:
```
{"status":"healthy","mode":"vulnerable"}
```
Verify the public file:
```
curl -s http://127.0.0.1:18080/files/readme.txt
```
Expected output:
```
This file is intentionally public.
```
Verify the controlled traversal behavior:
```
curl --path-as-is -i \
  http://127.0.0.1:18080/files/../private/proof.txt
```
Expected vulnerable output:
```
HTTP/1.1 200 OK
content-type: text/plain; charset=utf-8

PROHORI_PATH_TRAVERSAL_PROOF
```
Return to the repository root:
```
cd ../..
```
## Start Prohori AI
### Terminal 1
```
uv sync --locked --all-groups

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
Terminal 2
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

### 1. Review the inventory
Click the left-rail **Discover** button.

Click **Load lab inventory**.

Expected output:
```
Records loaded: 5.
```
Locate:
```
Path-traversal lab API
Asset ID: lab-api
Type: API
Environment: Lab
Discovery source: Built-in demo fixture
Verification: unverified
```
### 2. Create the investigation
Click the left-rail **Investigate** button.

Click **New investigation**.

```
Expected output:
Run: <generated UUID>
Status: awaiting_approval
Target: http://127.0.0.1:18080/
Check: Not identified in this run
```

The approval panel displays:
```
Investigation approval
Asset: lab-api

GET http://127.0.0.1:18080/files/readme.txt;
passively inspect the public lab file endpoint
```
### 3. Approve passive investigation
Click **Approve investigation**.

Expected output:
```
Status: awaiting_approval
Check: Path traversal
```
The evidence panel displays a **hypothesis** with:
```
{
  "asset_id": "lab-api",
  "kind": "path_traversal"
}
```

Passive evidence contains:
```
Authorized public file read succeeded.
No traversal was attempted during passive evidence collection.
```

The new approval panel displays:
```
Validation approval
Asset: lab-api

GET http://127.0.0.1:18080/files/../private/proof.txt;
attempt one controlled path-traversal read inside the disposable lab
```
Expand **Validation proposal** to show the bound proposal.
### 4. Approve validation
Click **Approve validation**.

The UI displays:
```
Processing...
```
Expected vulnerable result:
```
Status: completed
Check: Path traversal
```
The active evidence summary contains:
```
Approved path-traversal validation:
status=200;
private proof observed=True
```
The finding JSON contains:
```
{
  "status": "confirmed"
}
```
The audit timeline should include:
```
operator_approval
policy_decision
execution_intent
execution_result
proposal_created
operator_approval
policy_decision
execution_intent
execution_result
finding_created
```
The second approval advances the run directly to **completed**.

## Command-line workflow
The Python CLI exposes the path-traversal scenario.

Run:
```
uv run python -m prohori_ai.interfaces.cli
```
Initial output:
```
Run ID: <generated UUID>
Target: http://127.0.0.1:18080/files/readme.txt (fixed disposable local lab)
Controlled validation: /files/../private/proof.txt
```
The first approval request contains:
```
{
  "gate": "investigation",
  "asset_id": "lab-api",
  "operation": "GET http://127.0.0.1:18080/files/readme.txt; passively inspect the public lab file endpoint"
}
```

Enter:
```
approve
```
The CLI collects passive evidence and presents the validation approval request.

Enter:
```
approve
```
Expected final fields in vulnerable mode:
```
{
  "status": "completed",
  "hypothesis": {
    "asset_id": "lab-api",
    "kind": "path_traversal"
  },
  "finding": {
    "status": "confirmed"
  }
}
```

## Demonstrate the remediated result
Stop the vulnerable lab and start the remediated version:
```
cd labs/path_traversal

docker compose down

LAB_MODE=remediated docker compose up --build -d

curl -s http://127.0.0.1:18080/health
```
Expected output:
```
{"status":"healthy","mode":"remediated"}
```
Repeat the controlled request:
```
curl --path-as-is -i \
  http://127.0.0.1:18080/files/../private/proof.txt
```
Expected output:
```
HTTP/1.1 403 Forbidden
content-type: application/json

{"detail":"Access denied"}
```
Confirm normal behavior:
```
curl -s http://127.0.0.1:18080/files/readme.txt
```
Expected output:
```
This file is intentionally public.
```
Create a new UI investigation or start a new CLI run. Approve the investigation and validation again.

Expected final result:
```
Status: completed
```
Active evidence:
```
Approved path-traversal validation:
status=403;
private proof observed=False
```
Finding:
```
{
  "status": "rejected"
}
```
Cleanup
```
cd labs/path_traversal
docker compose down
```