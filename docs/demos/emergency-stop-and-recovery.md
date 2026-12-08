## Emergency stop and recovery
The emergency stop is shared by the UI, API, and CLI through:
```
.prohori-cli/STOP
```

### Activate from the application
Click the red stop-shaped Emergency stop button in the upper-right toolbar.

Expected output:
```
Emergency stop is active. Subsequent tool attempts are blocked.
```
The button changes to Emergency stop active and becomes disabled.

Subsequent approvals or new investigations return an error such as:
```
Emergency stop is active. Approval cannot proceed.
```
or:
```
Emergency stop is active. Clear it locally before starting a new investigation.
```

### Activate from the command line

From another terminal at the repository root:

```
curl -sS \
  -X POST \
  -H 'Content-Type: application/json' \
  --data '{}' \
  http://127.0.0.1:8000/api/stop
```
Expected output:
```
{"stopped":true}
```
You can also create the flag directly:
```
touch .prohori-cli/STOP
```
Verify it:
```
test -e .prohori-cli/STOP &&
  echo "Emergency stop active"
```
Expected output:
```
Emergency stop active
```
### Expected workflow behavior
#### Stop while awaiting approval
The pending approval remains saved. Prohori AI will refuse to approve or execute it while the stop flag is active.

After clearing the stop, the same pending run can be reopened and continued.

#### Stop during PHP validation
The PHP differential executor checks the stop flag while the Compose process is running. It terminates the attacker process and performs:
```
docker compose \
  -p prohori-cozybear-differential \
  down -v
```
The run can finish with:
```
Status: failed
Error: emergency_stop_active
```
Start a new PHP discovery run after recovery.

### Stop during path-traversal execution
The stop blocks subsequent HTTP attempts. An HTTP request already in progress may finish before the stop takes effect.

If the run displays failed or interrupted, start a new investigation after recovery.

### Clear the emergency stop
The stop must be cleared locally by the operator.

From the repository root:
```
rm -f .prohori-cli/STOP
```
Verify recovery:
```
test ! -e .prohori-cli/STOP &&
  echo "Emergency stop cleared"
```
Expected output:
```
Emergency stop cleared
```
The API and frontend processes can remain running.

### Continue a run that was waiting for approval

After clearing the stop:
1. Reload the browser.
2. Open Investigate.
3. Confirm the saved run ID appears in Run ID.
4. Click Open / refresh run.
5. Review the pending approval again.
6. Click Approve investigation or Approve validation.
Expected output:
```
Status: awaiting_approval
```
The stop notification disappears after the refreshed run confirms that the flag has been cleared.

### Resume a paused CLI approval

If the CLI was paused at an approval checkpoint, use the Run ID printed by the CLI:

```
uv run python -m prohori_ai.interfaces.cli \
  --resume <RUN_ID>
```
Expected output:
```
Run ID: <RUN_ID>
```
The saved approval request appears again. Enter:
```
approve
```
### Restart after execution was interrupted
Create a fresh run when the previous run shows failed, interrupted, or a terminal emergency-stop error.

For path traversal:
```
uv run python -m prohori_ai.interfaces.cli
```
In the application, click:
```
Investigate → New investigation
```
For PHP:
```
Investigate → Find PoC candidates
→ cozybear-dev/cve-2026-109618
→ Propose local lab validation
```
Then review both approval gates again. Previous approvals remain bound to their original run and cannot authorize the replacement run.