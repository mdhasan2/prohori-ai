"""Single-operator local CLI slice. No LLM, arbitrary target, or shell execution."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from prohori_ai.application.local_workflow import (
    HOST,
    PORT,
    PUBLIC_PATH,
    TRAVERSAL_PATH,
)
from prohori_ai.application.local_workflow_service import (
    LocalWorkflowService,
    RunNotFoundError,
)
from prohori_ai.orchestration.checkpoints import (
    CLI_CHECKPOINT_FILE,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", metavar="RUN_ID")
    args = parser.parse_args()

    directory = Path(".prohori-cli")

    service = LocalWorkflowService(
        directory,
        checkpoint_file=CLI_CHECKPOINT_FILE,
    )

    try:
        if args.resume:
            run_id = str(UUID(args.resume))

            try:
                run = service.get_run(run_id)
            except RunNotFoundError:
                parser.error("Unknown run ID")

            if run["status"] == "interrupted":
                parser.error("Run was interrupted during execution; start a new run")
        else:
            run = service.create_run()
            run_id = run["run_id"]

        print(f"Run ID: {run_id}")

        print(f"Target: http://{HOST}:{PORT}{PUBLIC_PATH} (fixed disposable local lab)")

        print(f"Controlled validation: {TRAVERSAL_PATH}")

        while run["pending_approval"] is not None:
            request = run["pending_approval"]

            print(json.dumps(request, indent=2))

            print("Type approve to authorize, 'reject' to deny, or 'pause' to resume later.")

            try:
                answer = input("> ").strip().lower()
            except EOFError:
                answer = "pause"

            if answer == "pause":
                print(
                    "\nWorkflow paused. No approval decision recorded.\n"
                    "Resume using:\n"
                    "uv run python -m prohori_ai.interfaces.cli "
                    f"--resume {run_id}"
                )
                return

            if answer in ("reject", ""):
                approved = False
            elif answer == "approve":
                approved = True
            else:
                print("Invalid input. Use approve, reject, or pause.")
                continue

            run = service.decide(
                run_id=run_id,
                expected_gate=request["gate"],
                expected_binding=request["binding"],
                approved=approved,
            )

        final = run["state"]
        print(json.dumps(final, indent=2))

        if run["status"] == "failed":
            raise SystemExit(1)

    except KeyboardInterrupt:
        print("Interrupted. Pending approval checkpoints can be resumed with the Run ID.")
        raise SystemExit(130) from None


if __name__ == "__main__":
    main()
