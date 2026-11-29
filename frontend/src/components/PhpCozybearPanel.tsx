import { useState } from "react"
import type {
    PhpCozybearReadiness,
    PhpCozybearTargetStatus,
    PhpValidationResult,
} from "../api/types"
import { getCozybearReadinss, getCozybearTargetStatus, runCozybearValidation } from "../api/client"

export default function PhpCozybearPanel() {
    const [readiness, setReadiness] = useState<PhpCozybearReadiness | null>(null)
    const [target, setTarget] = useState<PhpCozybearTargetStatus | null>(null)
    const [armed, setArmed] = useState(false)
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState('')
    const [result, setResult] = useState<PhpValidationResult | null>(null)

    async function loadStatus() {
        setError('')
        setResult(null)
        setArmed(false)

        try {
            const [nextReadiness, nextTarget] = await Promise.all([
                getCozybearReadinss(),
                getCozybearTargetStatus(),
            ])
            setReadiness(nextReadiness)
            setTarget(nextTarget)
        } catch (cause) {
            setReadiness(null)
            setTarget(null)
            setError(cause instanceof Error ? cause.message : 'Status check failed.')
        }
    }

    async function validate() {
        if (
            busy ||
            !armed ||
            !readiness?.execution_enabled ||
            target?.status !== 'available'
        ) return

        setBusy(true)
        setError('')
        setResult(null)

        try {
            setResult(await runCozybearValidation())
        } catch (cause) {
            setError(cause instanceof Error ? cause.message: 'Validation failed.')
        } finally {
            setBusy(false)
        }
    }

    const canRun = Boolean(
        readiness?.execution_enabled &&
        target?.status === 'available' &&
        armed &&
        !busy
    )

    return (
        <section aria-labelledby="cozybear-heading">
            <h2 id="cozybear-heading">CVE-2026-109618 · Cozybear PoC</h2>

            <button type="button" disabled={busy} onClick={() => void loadStatus()}>
                Check Cozybear readiness and target
            </button>

            {readiness && (
                <p role="status">
                    Cozybear setup: {readiness.readiness}
                </p>
            )}

            {target && (
                <p role="status">
                    Cozybear target: {target.status}
                    {target.status === 'unavailable' ? ` (${target.reason})` : ''}
                </p>
            )}
            <p>
                <a
                    href={
                        'https://github.com/cozybear-dev/cve-2026-109618/blob/' +
                        '6f4b4190d773c9a50330002ef54a1efaf9bc47e5/' +
                        'attacker/exploit.py'
                    }
                >
                    Cozybear PoC source
                </a>
            </p>

            <label>
                <input
                    type="checkbox"
                    checked={armed}
                    disabled={
                        busy ||
                        !readiness?.execution_enabled ||
                        target?.status !== 'available'
                    }
                    onChange={(event) => setArmed(event.target.checked)}
                />
                Enable Cozybear validation
            </label>

            <button
                type="button"
                disabled={!canRun}
                onClick={() => void validate()}
            >
                {busy ? 'Running Cozybear validation...' : 'Run Cozybear validation'}
            </button>

            {error && <p role="alert">{error}</p>}
            {result && (
                <p role="status">
                    Cozybear validation: {result.status} ({result.reason})
                    {result.proof && <> - <code>{result.proof}</code></>}
                </p>
            )}
        </section>
    )
}
