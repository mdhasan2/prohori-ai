import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import type { PhpDemoReadiness } from '../api/types'
import PhpDemoPanel from './PhpDemoPanel'

const readiness: PhpDemoReadiness = {
    scenario_id: 'php2shell-lab',
    asset_id: 'demo-php-app',
    readiness: 'not_configured',
    execution_enabled: false,
    poc_revision: 'df8b16fe69ab7218f496b5d88127253fc90ff92e',
}

const fetchMock = vi.fn<typeof fetch>()

function jsonResponse(body: unknown, status = 200): Response {
    return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json'},
    })
}

function loadReadiness() {
    fireEvent.click(
        screen.getByRole('button', { name: 'Load PHP demo readiness' }),
    )
}

beforeEach(() => {
    localStorage.clear()
    fetchMock.mockReset()
    fetchMock.mockImplementation(async () => jsonResponse(readiness))
    vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
    vi.unstubAllGlobals()
})

describe('PhpDemoPanel', () => {
    it('loads on request and keeps execution unavailable', async () => {
        render(<PhpDemoPanel />)

        expect(fetchMock).not.toHaveBeenCalled()
        expect(screen.getByText('Readiness not loaded.')).toBeInTheDocument()

        loadReadiness()

        expect(screen.getByRole('status')).toHaveTextContent(
            'Loading PHP demo readiness...',
        )

        expect(
            await screen.findByText('PHP lab setup: Not configured.'),
        ).toBeInTheDocument()

        expect(screen.getByText('demo-php-app')).toBeInTheDocument()
        expect(
            screen.getByRole('link', { name: 'Reviewed PoC source' }),
        ).toHaveAttribute(
            'href',
            'https://github.com/eness/php2shell-CVE-2026-109618-CVE-2026-109619-PoC' +
                `/blob/${readiness.poc_revision}/poc_109618.py`,
        )

        expect(
            screen.queryByRole('button', { name: 'Run PHP validation' }),
        ).not.toBeInTheDocument()
        expect(
            screen.getByText(/Use New Bookworm investigation to request approval/),
        ).toBeInTheDocument()

        expect(fetchMock).toHaveBeenCalledTimes(1)
        expect(fetchMock).toHaveBeenCalledWith(
            '/api/demos/php/readiness',
            expect.objectContaining({
                headers: { Accept: 'application/json' },
            }),
        )
    })

    it('shows an access denial without a readiness report', async () => {
        fetchMock.mockResolvedValueOnce(
            jsonResponse({ detail: 'Request origin is not allowed.'}, 403),
        )

        render(<PhpDemoPanel />)
        loadReadiness()

        expect(await screen.findByRole('alert')).toHaveTextContent(
            'Request origin is not allowed.',
        )
        expect(
            screen.queryByText('PHP lab setup: Not configured.'),
        ).not.toBeInTheDocument()
    })

    it.each([
        { execution_enabled: true },
        { readiness: 'ready' },
        { poc_revision: '../main' },
        { asset_id: 'another-asset' },
        { execution_enabled: 0 },
        { execution_enabled: '' },
    ])('rejects an unsupported contract: %j', async (overrides) => {
        fetchMock.mockResolvedValueOnce(
            jsonResponse({ ...readiness, ...overrides }),
        )

        render(<PhpDemoPanel />)
        loadReadiness()

        expect(await screen.findByRole('alert')).toHaveTextContent(
            'Server returned an invalid PHP demo readiness response.',
        )
        expect(
            screen.queryByRole('button', { name: 'Run PHP validation' }),
        ).not.toBeInTheDocument()
        expect(
            screen.queryByRole('link', { name: 'Reviewed PoC source' }),
        ).not.toBeInTheDocument()
    })

    it('supports retry after a network failure', async () => {
        fetchMock.mockRejectedValueOnce(new Error('Network unavailable'))

        render(<PhpDemoPanel />)
        loadReadiness()

        expect(await screen.findByRole('alert')).toHaveTextContent(
            'Network unavailable',
        )

        loadReadiness()

        expect(
            await screen.findByText('PHP lab setup: Not configured.'),
        ).toBeInTheDocument()
        expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })

    it("works inside App without changing run input or making mutations", async () => {
        fetchMock.mockImplementation(async (input) => {
            if (input === '/api/health') {
                return jsonResponse({
                    status: 'ok',
                    access_mode: 'local_only',
                    identity_mode: 'unconfigured',
                })
            }
            if (input === '/api/demos/php/readiness') {
                return jsonResponse(readiness)
            }
            throw new Error(`Unexpected request: ${String(input)}`)
        })

        render(<App />)

        await screen.findByText('Operator identity: not configured.')

        fireEvent.click(screen.getByRole('button', { name: 'Investigate' }))

        const input = screen.getByRole('textbox', { name: 'Run ID' })
        fireEvent.change(input, { target: { value: 'draft-run-id' } })

        const panel = within(
            screen.getByRole('region', { name: 'PHP vulnerability demo' }),
        )
        fireEvent.click(
            panel.getByRole('button', { name: 'Load PHP demo readiness' }),
        )

        await panel.findByText('PHP lab setup: Not configured.')

        expect(input).toHaveValue('draft-run-id')
        expect(fetchMock).toHaveBeenCalledTimes(2)

        for (const [, options] of fetchMock.mock.calls) {
            expect(options?.method ?? 'GET').toBe('GET')
        }
    })

})