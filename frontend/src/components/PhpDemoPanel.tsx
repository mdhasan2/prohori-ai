import { useState } from 'react'
import type { PhpDemoReadiness} from '../api/types';
import { getPhpDemoReadiness } from '../api/client';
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

export default function PhpDemoPanel() {
    const [state, setState] = useState<PanelState>({ status: 'idle'})

    async function loadReadiness() {
        if (state.status === 'loading') return

        setState({ status: 'loading'})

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

            <p id="php-demo-execution-note">
                {state.status === 'loaded' && state.data.execution_enabled
                    ? 'Runs the pinned PoC against the local Bookworm fixture only.'
                    : 'Set up the local fixture and enable the server switch first.'}
            </p>

            <p>Use New Bookworm investigation to request approval and run this PoC</p>

        </section>
    )
}