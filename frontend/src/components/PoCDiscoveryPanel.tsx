import { useState } from 'react'
import { getPoCCandidates } from '../api/client'
import type { DiscoveryReview } from '../api/types'

type PanelState =
    | { status: 'idle' }
    | { status: 'loading' }
    | { status: 'ready'; review: DiscoveryReview }
    | { status: 'error'; message: string }

interface Props {
    stopped: boolean
}

export default function PoCDiscoveryPanel({ stopped }: Props ) {
    const [state, setState] = useState<PanelState>({ status: 'idle' })

    async function search() {
        if (stopped || state.status === 'loading') return

        setState({ status: 'loading' })
        try {
            setState({
                status: 'ready',
                review: await getPoCCandidates(),
            })
        } catch (cause) {
            setState({
                status: 'error',
                message: cause instanceof Error
                    ? cause.message
                    : 'PoC discovery failed.',
            })
        }
    }

    return (
        <section aria-labelledby="poc-discovery-heading">
            <h2 id="poc-discovery-heading">Red Agent · PoC discovery </h2>
            <p>
                Synthetic PHP exposure. Search results are unverified
                repositories for review; no PoC is downloaded or run.
            </p>

            <button
                type="button"
                disabled={stopped || state.status === 'loading'}
                onClick={() => void search()}
            >
                {state.status === 'loading'
                    ? 'Searching...'
                    : 'Find PoC candidates'}
            </button>

            {state.status === 'idle' && <p>Search not started.</p>}
            {state.status === 'loading' && (
                <p role="status">Searching public repository metadata...</p>
            )}
            {state.status === 'error' && (
                <p role="alert">{state.message}</p>
            )}

            {state.status === 'ready' && (
                <>
                    <p role="status">
                        {state.review.proposals.length} candidates for{' '}
                        {state.review.exposure.cve_id}.
                    </p>
                    <p>
                        Coverage: {state.review.search_complete
                            ? 'Configured search completed'
                            : 'Incomplete; additional results may exist'}
                    </p>
                    <p>
                        Captured:{' '}
                        <time dateTime={state.review.captured_at}>
                            {state.review.captured_at}
                        </time>
                    </p>
                    <p>
                        Search payload SHA-256:{' '}
                        <code>{state.review.snapshot_sha256}</code>
                    </p>
                    <details>
                        <summary>Discovery snapshot JSON</summary>
                        <p>
                            The digest covers the exposure, sorted candidates, and search
                            completeness. Captured time is excluded.
                        </p>
                        <pre>{JSON.stringify(state.review, null, 2)}</pre>
                    </details>

                    {state.review.proposals.length === 0 ? (
                        <p>No candidate returned by this search.</p>
                    ): (
                        <ul>
                            {state.review.proposals.map((proposal) => (
                                <li key={proposal.proposal_id}>
                                    <a
                                        href={proposal.candidate.source_url}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                    >
                                        {proposal.candidate.repository}
                                    </a>
                                    {' · '}Review required
                                </li>
                            ))}
                        </ul>
                    )}
                </>
            )}
        </section>
    )
}