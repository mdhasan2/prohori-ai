import "@testing-library/jest-dom/vitest"
import {
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import App from "./App"

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
    localStorage.clear()
    fetchMock.mockReset()
    fetchMock.mockResolvedValue(
        new Response(
            JSON.stringify({
                status: 'ok',
                access_mode: 'local_only',
                identity_mode: 'unconfigured',
            }),
            {
                status: 200,
                headers: { 'Content-Type': 'application/json' },
            },
        ),
    )
    vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
    vi.unstubAllGlobals()
})

function openPanel(name: 'Discover' | 'Investigate') {
    const rail = screen.getByRole('navigation', {
        name: 'Console navigation',
    })
    fireEvent.click(within(rail).getByRole('button', { name }))
}

describe('Security Control Center foundation', () => {
    it('provides an accessible page identity', async () => {
        render(<App />)

        expect(screen.getByRole('main')).toBeInTheDocument()
        expect(
            screen.getByRole('heading', {
                level: 1,
                name: 'Security Control Center',
            }),
        ).toBeInTheDocument()

        expect(screen.getByRole('status')).toHaveTextContent(
            'API mode: Unconfirmed.',
        )

        await waitFor(() => {
            expect(screen.getByRole('status')).toHaveTextContent(
                'Backend: Connected. API mode: Local-only.',
            )
        })

        expect(fetchMock).toHaveBeenCalledWith(
            '/api/health',
            expect.objectContaining({
                headers: { Accept: 'application/json' },
            }),
        )

        openPanel('Investigate')

        expect(
            screen.getByRole('button', { name: 'New investigation' }),
        ).toBeInTheDocument()
    })

    it('shows a denied request without confirming access', async() =>{
        fetchMock.mockResolvedValue(
            new Response(
                JSON.stringify({ detail: 'Local operator access only.' }),
                {
                    status: 403,
                    headers: { 'Content-Type': 'application/json' },
                },
            ),
        )

        render(<App />)

        expect(await screen.findByRole('alert')).toHaveTextContent(
            'Local operator access only.',
        )
        expect(screen.getByRole('status')).toHaveTextContent(
            'Backend: Unavailable. API mode: Unconfirmed.',
        )

        fireEvent.click(
            screen.getByRole('button', {
                name: 'Switch to light theme',
            }),
        )

        expect(screen.getByRole('alert')).toHaveTextContent(
            'Local operator access only.',
        )
        expect(screen.getByRole('status')).toHaveTextContent(
            'Backend: Unavailable. API mode: Unconfirmed.',
        )
        expect(fetchMock).toHaveBeenCalledTimes(1)
    })



    it('rejects an older or incomplete health contract', async () => {
        fetchMock.mockResolvedValue(
            new Response(JSON.stringify({ status: 'ok' }), {
                status: 200,
                headers: { 'Content-Type': 'application/json' },
            }),
        )

        render(<App />)

        expect(await screen.findByRole('alert')).toHaveTextContent(
            'Backend did not confirm local-only access.',
        )
        expect(screen.getByRole('status')).toHaveTextContent(
            'API mode: Unconfirmed.',
        )
    })

    it('reports a network failure', async () => {
        fetchMock.mockRejectedValue(new Error('Network unavailable'))

        render(<App />)

        expect(await screen.findByRole('alert')).toHaveTextContent(
            'Network unavailable',
        )
        expect(screen.getByRole('status')).toHaveTextContent(
            'API mode: Unconfirmed.',
        )
    })

    it.each([undefined, 'authenticated'])(
        'rejects an unsupported identity mode: %s',
        async (identityMode) => {
            fetchMock.mockResolvedValue(
                new Response(
                    JSON.stringify({
                        status: 'ok',
                        access_mode: 'local_only',
                        identity_mode: identityMode,
                    }),
                    {
                        status: 200,
                        headers: {
                            'Content-Type': 'application/json',
                        },
                    },
                ),
            )

            render(<App />)

            expect(await screen.findByRole('alert')).toHaveTextContent(
                'Backend did not confirm the operator identity mode.',
            )

            expect(
                screen.getByText('Operator identity: unconfirmed.'),
            ).toBeInTheDocument()
        },
    )

    it('keeps run input while navigating without API mutations', async () => {
        render(<App />)

        expect(
            await screen.findByText(
                'Operator identity: not configured.',
            ),
        ).toBeInTheDocument()

        openPanel('Investigate')

        const input = screen.getByRole('textbox', {
            name: 'Run ID',
        })

        fireEvent.change(input, {
            target: { value: 'draft-run-id' },
        })

        openPanel('Discover')

        expect(screen.getByRole('region', { name: 'Discover'})).toBeVisible()
        expect(screen.queryByRole('textbox', { name: 'Run ID' })).not.toBeInTheDocument()

        openPanel('Investigate')

        expect(screen.getByRole('textbox', { name: 'Run ID' })).toHaveValue(
            'draft-run-id',
        )
        expect(
            screen.getByRole('button', { name: 'Emergency stop' }),
        ).toBeVisible()

        expect(fetchMock).toHaveBeenCalledTimes(1)
    })

    it('saves theme without losing run input or making API requests', async () => {
        render(<App />)

        expect(
            await screen.findByText(
                'Operator identity: not configured.',
            ),
        ).toBeInTheDocument()

        openPanel('Investigate')

        const input = screen.getByRole('textbox', {
            name: 'Run ID',
        })

        fireEvent.change(input, {
            target: { value: 'draft-run-id' },
        })

        fireEvent.click(
            screen.getByRole('button', {
                name: 'Switch to light theme',
            }),
        )

        expect(localStorage.getItem('prohori:theme')).toBe('light')
        expect(input).toHaveValue('draft-run-id')

        expect(screen.getByRole('status')).toHaveTextContent(
            'Backend: Connected. API mode: Local-only.',
        )
        expect(
            screen.getByText('Operator identity: not configured.'),
        ).toBeInTheDocument()

        expect(fetchMock).toHaveBeenCalledTimes(1)
    })
})