import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import PhpDemoPanel from './PhpDemoPanel'
import PhpLabHealthPanel from './PhpLabHealthPanel'

const available = {
    status: 'available',
    observation: {
        fixture_id: 'prohori-php-health',
        php_version: '8.4.99',
        sapi: 'cli-server',
        architecture: 'aarch64'
    },
}

const fetchMock = vi.fn<typeof fetch>()

function jsonResponse(body: unknown, status = 200): Response {
    return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json' },
    })
}

function checkHealth() {
    fireEvent.click(
        screen.getByRole('button', { name: 'Check PHP lab health' }),
    )
}

beforeEach(() => {
    fetchMock.mockReset()
    fetchMock.mockImplementation(async () => jsonResponse(available))
    vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
    vi.unstubAllGlobals()
})

it('checks on demand and never enables PHP validation', async () => {
    render(<PhpDemoPanel />)
    
    expect(fetchMock).not.toHaveBeenCalled()
    checkHealth()

    expect(
        await screen.findByText('Last health check: PHP fixture responded.'),
    ).toBeInTheDocument()
    expect(screen.getByText('8.4.99')).toBeInTheDocument()
    expect(screen.getByText('aarch64')).toBeInTheDocument()

    expect(
        screen.queryByRole('button', { name: 'Run PHP validation' }),
    ).not.toBeInTheDocument()

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith(
        '/api/demos/php/lab-health',
        expect.objectContaining({
            headers: { Accept: 'application/json' },
        }),
    )
})

it('removes a previous observation when the fixture becomes unavailable', async () => {
    render(<PhpLabHealthPanel />)
    checkHealth()
    await screen.findByText('8.4.99')

    fetchMock.mockResolvedValueOnce(
        jsonResponse({ status: 'unavailable', reason: 'unreachable' }),
    )
    checkHealth()

    expect(
        await screen.findByText('The local PHP fixture could not be reached.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('8.4.99')).not.toBeInTheDocument()
})

it.each([
    { status: 'available' },
    {
        status: 'available',
        observation: { ...available.observation, fixture_id: 'other' },
    },
    {
        status: 'available',
        observation: { ...available.observation, php_version: 80499 },
    },
    { status: 'unavailable', reason: 'unknown' },
    {
        staus: 'unavailable',
        reason: 'timeout',
        observation: available.observation,
    },
])('rejects an invalid health contract: %j', async(body) => {
    fetchMock.mockResolvedValueOnce(jsonResponse(body))
    render(<PhpLabHealthPanel />)
    checkHealth()
    
    expect(await screen.findByRole('alert')).toHaveTextContent(
        'Server returned an invalid PHP lab health response.',
    )
})

it('shows access denial without claiming fixture availability', async () => {
    fetchMock.mockResolvedValueOnce(
        jsonResponse({ detail: 'Request origin is not allowed.' }, 403),
    )
    render(<PhpLabHealthPanel />)
    checkHealth()

    expect(await screen.findByRole('alert')).toHaveTextContent(
        'Request origin is not allowed.',
    )
    expect(screen.queryByText('8.4.99')).not.toBeInTheDocument()
})

it('allows retry after a network failure', async () => {
    fetchMock.mockRejectedValueOnce(new Error('Network unavailable'))
    render(<PhpLabHealthPanel />)
    checkHealth()

    expect(await screen.findByRole('alert')).toHaveTextContent(
        'Network unavailable',
    )

    checkHealth()
    await screen.findByText('8.4.99')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})