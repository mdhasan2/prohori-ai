import '@testing-library/jest-dom/vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { DiscoveryReview } from "../api/types"
import PoCDiscoveryPanel from "./PoCDiscoveryPanel"

const review: DiscoveryReview = {
    exposure: {
        asset_id: 'demo-php-app',
        cve_id: 'CVE-2026-109618',
        component: 'PHP mod_php',
        version: '8.4.26',
        evidence_id: 'demo-php-8.4.26-fixture',
    },
    proposals: [{
        proposal_id: 'a'.repeat(64),
        asset_id: 'demo-php-app',
        cve_id: 'CVE-2026-109618',
        exposure_evidence_id: 'demo-php-8.4.26-fixture',
        candidate: {
            cve_id: 'CVE-2026-109618',
            repository: 'example/first',
            source_url: 'https://github.com/example/first',
            source: 'github_repository_search',
        },
        status: 'review_required',
    }],
    search_complete: true,
    captured_at: '2026-12-03T05:00:00+00:00',
    snapshot_sha256: 'b'.repeat(64),
}

const fetchMock = vi.fn<typeof fetch>()
beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
    vi.unstubAllGlobals()
})

it('searches only on click and shows the complete snapshot', async () => {
    fetchMock.mockResolvedValueOnce(
        new Response(JSON.stringify(review), {
            status: 200,
            headers: {
                'Content-Type': 'application/json',
            },
        }),
    )
    render(<PoCDiscoveryPanel stopped={false} />)

    expect(fetchMock).not.toHaveBeenCalled()
    fireEvent.click(
        screen.getByRole('button', { name: 'Find PoC candidates' }),
    )

    expect(
        await screen.findByText('Coverage: Configured search completed'),
    ).toBeInTheDocument()
    expect(screen.getByText(/Search payload SHA-256:/)).toBeInTheDocument()
    expect(screen.getByText(review.captured_at)).toBeInTheDocument()
    expect(
        screen.getByRole('link', { name: 'example/first' }),
    ).toHaveAttribute('rel', 'noopener noreferrer')
    expect(
        screen.queryByRole('button', { name: /run poc/i }),
    ).not.toBeInTheDocument()

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith(
        '/api/red/poc-candidates',
        expect.objectContaining({
            headers: expect.objectContaining({
                Accept: 'application/json',
            }),
        }),
    )
})

it('shows an empty, incomplete search without offering execution', async () => {
    const incompleteReveiw: DiscoveryReview = {
        ...review,
        proposals: [],
        search_complete: false,
    }
    fetchMock.mockResolvedValueOnce(
        new Response(JSON.stringify(incompleteReveiw), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
        }),
    )

    render(<PoCDiscoveryPanel stopped={false} />)
    fireEvent.click(
        screen.getByRole('button', { name: 'Find PoC candidates' }),
    )

    expect(
        screen.queryByRole('button', { name: /run poc/i }),
    ).not.toBeInTheDocument()
})