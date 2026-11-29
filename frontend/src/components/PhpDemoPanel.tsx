import { useState } from 'react'
import type { PhpDemoReadiness, PhpValidationResult } from '../api/types';
import { getPhpDemoReadiness, runPhpValidation } from '../api/client';
// import type { PhpDemoReadiness } from '../api/types';
// import { getPhpDemoReadiness } from '../api/client';
import PhpLabHealthPanel from './PhpLabHealthPanel';
import PhpPocCompatibilityPanel from './PhpPocCompatibilityPanel';
import PhpBookwormPanel from './PhpBookwormPanel';

const POC_REPOSITORY =
    'https://github.com/eness/php2shell-CVE-2026-109618-CVE-2026-109619-PoC'

type PanelState =
    | { status: 'idle' }
    | { status: 'loading'}
    | { status: 'loaded'; data: PhpDemoReadiness }
    | { status: 'error'; message: string}

type ValidationState =
    | { status: 'idle' }
    | { status: 'running' }
    | { status: 'done'; result: PhpValidationResult }
    | { status: 'error'; message: string }

export default function PhpDemoPanel() {
    const [state, setState] = useState<PanelState>({ status: 'idle'})
    const [validationArmed, setValidationArmed] = useState(false)
    const [validation, setValidation] = useState<ValidationState>({
        status: 'idle',
    })

    async function loadReadiness() {
        if (state.status === 'loading') return

        setState({ status: 'loading'})
        setValidationArmed(false)
        setValidation({ status: 'idle' })

        try {
            const data = await getPhpDemoReadiness()
            setState({ status: 'loaded', data})
        } catch (cause) {
            setState({
                status: 'error',
                message:
                    cause instanceof Error
                        ? cause.message
                        : 'Unable to load PHP demo readiness'
            })
        }
    }

    async function validate() {
        if (
            state.status !== 'loaded' ||
            !state.data.execution_enabled ||
            !validationArmed ||
            validation.status === 'running'
        ) return

        setValidation({ status: 'running' })
        try {
            setValidation({
                status: 'done',
                result: await runPhpValidation(),
            })
        } catch (cause) {
            setValidation({
                status: 'error',
                message: cause instanceof Error
                    ? cause.message
                    : 'PHP validation failed.',
            })
        }
    }

    return (
        <section aria-labelledby="php-demo-heading">
            <h2 id="php-demo-heading">PHP vulnerability demo</h2>

            <p>
                Planned lab scenario for CVE-2026-109618 and
                CVE-2026-109619. Loading readiness does not test a target.
            </p>

            <button
                type="button"
                disabled={state.status === 'loading'}
                onClick={() => void loadReadiness()}
            >
                Load PHP demo readiness
            </button>

            {state.status === 'idle' && <p>Readiness not loaded.</p>}

            {state.status === 'loading' && (
                <p role="status">Loading PHP demo readiness...</p>
            )}

            {state.status === 'error' && (
                <p role="alert">{state.message}</p>
            )}

            {state.status === 'loaded' && (
                <>
                    {/* <p role="status"> PHP lab setup: Not configured.</p> */}
                    <p role="status">
                        PHP lab setup: {state.data.execution_enabled
                            ? 'Configured.'
                            : 'Not configured.'}
                    </p>


                    <p>
                        Inventory asset: <code>{state.data.asset_id}</code>
                    </p>
                    <p>
                        This asset remains synthetic and unverified.
                        No PHP target has been assessed by this feature.
                    </p>
                    <p>
                        <a
                            href={`${POC_REPOSITORY}/blob/${state.data.poc_revision}/poc_109618.py`}
                        >
                            Reviewed PoC source
                        </a>
                    </p>
                </>
            )}

            <PhpLabHealthPanel />

            <PhpPocCompatibilityPanel />

            <PhpBookwormPanel />

            <label>
                <input
                    type="checkbox"
                    role="switch"
                    checked={validationArmed}
                    disabled={
                        state.status !== 'loaded' ||
                        !state.data.execution_enabled ||
                        validation.status === 'running'
                    }
                    onChange={(event) => setValidationArmed(event.target.checked)}
                />
                Enable local PHP validation
            </label>

            <p id="php-demo-execution-note">
                {/* PHP validation is unavailable in this build */}
                {state.status === 'loaded' && state.data.execution_enabled
                    ? 'Runs the pinned PoC against the local Bookworm fixture only.'
                    : 'Set up the local fixture and enable the server switch first.'}
            </p>

            <button
                type="button"
                // disabled
                disabled={
                    state.status !== 'loaded' ||
                    !state.data.execution_enabled ||
                    !validationArmed ||
                    validation.status === 'running'
                }
                aria-describedby="php-demo-execution-note"
                onClick={() => void validate()}
            >
                Run PHP validation
            </button>

            {validation.status === 'running' && (
                <p role="status">Running PHP validation...</p>
            )}
            {validation.status === 'error' && (
                <p role="alert">{validation.message}</p>
            )}
            {validation.status === 'done' && (
                <p role="status">
                    PHP validation: {validation.result.status}
                    {' '}({validation.result.reason})
                    {validation.result.proof && (
                        <> - <code>{validation.result.proof}</code></>
                    )}
                </p>
            )}
        </section>
    )
}