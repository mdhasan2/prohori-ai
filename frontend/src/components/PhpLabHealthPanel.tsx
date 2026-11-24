import { useState } from "react"
import { getPhpLabHealth } from "../api/client"
import type { PhpLabHealth } from "../api/types"

type HealthState =
    | { status: 'idle' }
    | { status: 'loading' }
    | { status: 'loaded'; data: PhpLabHealth }
    | { status: 'error'; message: string }

const unavailableMessages = {
    unreachable: 'The local PHP fixture could not be reached.',
    timeout: 'The local PHP fixture timed out.',
    invalid_response: 'The local PHP fixture returned an invalid response.',
} as const

export default function PhpLabHealthPanel() {
    const [state, setState] = useState<HealthState>({ status: 'idle' })

    async function checkHealth() {
        if (state.status === 'loading') return

        setState({ status: 'loading'})

        try {
            const data = await getPhpLabHealth()
            setState({ status: 'loaded', data})
        } catch (cause){
            setState({
                status: 'error',
                message:
                    cause instanceof Error
                        ? cause.message
                        : 'Unable to check PHP lab health.',
            })
        }
    }

    return (
        <div role="group" aria-labelledby="php-lab-health-heading">
            <h3 id="php-lab-health-heading"> PHP runtime health</h3>

            <p>   
                This check contacts the local health fixture. It does not
                validate a vulnerability or enable PHP execution.
            </p>

            <button
                type="button"
                disabled={state.status === 'loading'}
                onClick={() => void checkHealth()}
            >
                Check PHP lab health
            </button>

            {state.status === 'idle' && <p>PHP health not checked.</p>}

            {state.status === 'loading' && (
                <p role="status">Checking PHP lab health...</p>
            )}

            {state.status === 'error' && (
                <p role="alert">{state.message}</p>
            )}

            {state.status === 'loaded' && (
                <>
                    {state.data.status === 'unavailable' ? (
                        <p role="status">
                            {unavailableMessages[state.data.reason]}
                        </p>
                    ): (
                        <>
                            <p role="status">
                                Last health check: PHP fixture responded.
                            </p>
                            <dl>
                                <dt>PHP version</dt>
                                <dd>{state.data.observation.php_version}</dd>


                                <dt>Runtime interface</dt>
                                <dd>{state.data.observation.sapi}</dd>


                                <dt>Architecture</dt>
                                <dd>{state.data.observation.architecture}</dd>
                            </dl>
                        </>
                    )}
                </>
            )}

            <p>
                Health fixture only. PoC compatibility has not been verified.
                Inventory remains synthetic and unverified.
            </p>
        </div>
    )
}