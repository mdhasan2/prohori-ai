import { useState } from "react"
import { getPhpBookwormStatus } from "../api/client"
import type { PhpBookwormStatus } from "../api/types"

type State =
    | { phase: 'idle' }
    | { phase: 'loading' }
    | { phase: 'loaded'; data: PhpBookwormStatus }
    | { phase: 'error'; message: string }

export default function PhpBookwormPanel() {
    const [state, setState] = useState<State>({ phase: 'idle' })

    async function load() {
        if (state.phase === 'loading') return
        setState({ phase: 'loading' })

        try {
            setState({ phase: 'loaded', data: await getPhpBookwormStatus() })
        } catch (cause) {
            setState({
                phase: 'error',
                message: cause instanceof Error
                    ? cause.message
                    : 'Unable to check Bookworm target.',
            })
        }
    }

    return (
        <div role="group" aria-labelledby="php-bookworm-heading">
            <h3 id="php-bookworm-heading"> Bookworm target</h3>
            <button
                type="button"
                disabled={state.phase === 'loading'}
                onClick={() => void load()}
            >
                Check Bookworm target
            </button>

            {state.phase === 'idle' && <p>Target not checked.</p>}
            {state.phase === 'loading' && (
                <p role="status">Checking Bookworm target...</p>
            )}
            {state.phase === 'error' && (
                <p role="alert">{state.message}</p>
            )}
            {state.phase === 'loaded' && (
                state.data.status === 'unavailable' ? (
                    <p role="status">
                        Bookworm target unavailable: {state.data.reason}
                    </p>
                ) : (
                    <>
                        <p role="status">
                            {state.data.profile_match
                                ? 'Bookworm runtime prerequisites observed. PoC offsets unverified.'
                                : 'Bookworm runtime prerequisites differ from the expectec configuration.'}
                        </p>
                        <dl>
                            <dt>PHP</dt>
                            <dd>{state.data.observation.php_version}</dd>
                            <dt>Apache</dt>
                            <dd>{state.data.observation.apache_version}</dd>
                            <dt>SAPI</dt>
                            <dd>{state.data.observation.architecture}</dd>
                            <dt>Distribution</dt>
                            <dd>
                                {state.data.observation.distribution_id}{' '}
                                {state.data.observation.distribution_version}
                            </dd>
                            <dt>Prefork</dt>
                            <dd>
                                {state.data.observation.prefork_loaded
                                    ? 'Loaded'
                                    : 'Missing'}
                            </dd>
                        </dl>
                    </>
                )
            )}
        </div>
    )
}