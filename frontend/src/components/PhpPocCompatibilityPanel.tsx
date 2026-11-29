import { useState } from "react"
import { getPhpPocCompatibility } from "../api/client"
import type { PhpPocCompatibility } from "../api/types"

type State =
    | { status: 'idle' }
    | { status: 'loading'}
    | { status: 'loaded'; data: PhpPocCompatibility }
    | { status: 'error'; message: string }

export default function PhpPocCompatibilityPanel() {
    const [state, setState] = useState<State>({ status: 'idle' })

    async function load() {
        if (state.status === 'loading') return

        setState({ status: 'loading' })

        try {
            setState({
                status: 'loaded',
                data: await getPhpPocCompatibility(),
            })
        } catch (cause) {
            setState({
                status: 'error',
                message: cause instanceof Error
                    ? cause.message
                    : 'Unable to load PoC compatibility.',
            })
        }
    }
    return (
        <div role="group" aria-labelledby="php-poc-compatibility-heading">
            <h3 id="php-poc-compatibility-heading">PoC build compatibility</h3>
            <button
                type="button"
                disabled={state.status === 'loading'}
                onClick={() => void load()}
            >
                Compare reviewed image
            </button>

            {state.status === 'idle' && <p>Comparison not loaded.</p>}
            {state.status === 'loading' && (
                <p role="status">Loading image comparison...</p>
            )}
            {state.status === 'error' && (
                <p role="alert">{state.message}</p>
            )}
            {state.status === 'loaded' && (
                <>
                    <p role="status">
                        Profile mismatch: the reviewed amd64 image uses
                        Debian Trixie. The pinned PoC profile expects Bookworm.
                    </p>
                    <dl>
                        <dt>Architecture</dt>
                        <dd>{state.data.observed_architecture}</dd>
                        <dt>Expected base</dt>
                        <dd>{state.data.expected_distribution}</dd>
                        <dt>Reviewed image base</dt>
                        <dd>{state.data.observed_distribution}</dd>
                        <dt>Reviewed amd64 manifest</dt>
                        <dd><code>{state.data.observed_manifest_digest}</code></dd>
                    </dl>
                </>
            )}
            <p>Compatibility comparison only. Validation remains unavailable.</p>
        </div>
    )
}