import type {
    AuditEvent,
    DecisionRequest,
    HealthResponse,
    RunResponse,
    StopResponse,
    SecurityAsset,
    PhpDemoReadiness,
    PhpLabHealth,
    PhpPocCompatibility,
    PhpBookwormStatus,
    PhpBookwormObservation,
    PhpCozybearReadiness,
    PhpCozybearTargetStatus,
    DiscoveryReview,
} from './types'

import {
    ASSET_ENVIRONMENTS,
    ASSET_TYPES,
    DATA_CLASSIFICATIONS,
    DISCOVERY_SOURCES,
} from './types'

export class ApiError extends Error {
    readonly status: number

    constructor(status: number, message: string) {
        super(message)
        this.name = 'ApiError'
        this.status = status
    }
}

function errorMessage(body: unknown, fallback: string): string {
    if (typeof body !== 'object' || body === null) return fallback

    const detail = (body as Record<string, unknown>).detail

    if (typeof detail === 'string') return detail

    // FastAPI validation errors have an array-valued detail.
    if (Array.isArray(detail)) return JSON.stringify(detail)

    return fallback
}

async function request<T>(
    path: string,
    options: RequestInit = {},
): Promise<T> {
    const response = await fetch(`/api${path}`, {
        ...options,
        headers: {
            Accept: 'application/json',
            ...options.headers,
        },
    })

    const body: unknown = await response.json().catch(() => null)

    if (!response.ok) {
        throw new ApiError(
            response.status,
            errorMessage(body, `Request failed (${response.status})`),
        )
    }

    if (body === null) {
        throw new ApiError(response.status, 'Server returned invalid JSON.')
    }

    // Compile-time typing only; the backend validates its response models.
    return body as T

}

function post<T>( path: string, body: unknown): Promise<T> {
    return request<T>(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    })
}

export async function getHealth(): Promise<HealthResponse> {
    const body = await request<unknown>('/health')

    if(
        typeof body !== 'object' ||
        body === null ||
        !('status' in body) ||
        body.status !== 'ok' ||
        !('access_mode' in body) ||
        body.access_mode !== 'local_only'
    ) {
        throw new Error('Backend did not confirm local-only access.')
    }

    if (
        !('identity_mode' in body) ||
        body.identity_mode !== 'unconfigured'
    ) {
        throw new Error(
            'Backend did not confirm the operator identity mode.',
        )
    }

    return {
        status: 'ok',
        access_mode: 'local_only',
        identity_mode: 'unconfigured',
    }
}

export function createRun(
    scenarioId: 'path_traversal' | 'cozybear_php' | 'bookworm_php' = "path_traversal",
): Promise<RunResponse> {
    return post('/runs', { scenario_id: scenarioId })
}

export function getRun(runId: string): Promise<RunResponse> {
    return request(`/runs/${encodeURIComponent(runId)}`)
}

export function submitDecision(
    runId: string,
    decision: DecisionRequest,
): Promise<RunResponse> {
    return post(`/runs/${encodeURIComponent(runId)}/decision`, decision)
}

export function getAudit(runId: string): Promise<AuditEvent[]> {
    return request(`/runs/${encodeURIComponent(runId)}/audit`)
}

export function activateStop(): Promise <StopResponse> {
    return post('/stop', {})
}

function isSecurityAsset(value: unknown): value is SecurityAsset {
    if (typeof value !== 'object' || value === null) {
        return false
    }

    const asset = value as Record<string, unknown>

    const ownerIsValid =
        asset.owner_team === null ||
        (
            typeof asset.owner_team === 'string' &&
            asset.owner_team.trim().length > 0 &&
            asset.owner_team.length <= 120
        )

    return (
        typeof asset.asset_id === 'string' &&
        /^[a-z0-9][a-z0-9_-]{0,63}$/.test(asset.asset_id) &&
        typeof asset.name === 'string' &&
        asset.name.trim().length > 0 &&
        asset.name.length <= 200 &&
        ASSET_TYPES.some((type) => type === asset.asset_type) &&
        ownerIsValid &&
        ASSET_ENVIRONMENTS.some(
            (environment) => environment === asset.environment,
        ) &&
        DATA_CLASSIFICATIONS.some(
            (classification) =>
                classification === asset.data_classification,
        ) &&
        DISCOVERY_SOURCES.some(
            (source) => source === asset.discovery_source,
        ) &&
        asset.record_origin === 'synthetic' &&
        asset.verification_state === 'unverified'
    )
}

export async function getSecurityAssets(): Promise<SecurityAsset[]> {
    const body = await request<unknown>('/assets')

    if (!Array.isArray(body) || !body.every(isSecurityAsset)) {
        throw new Error('Server returned an invalid inventory response.')
    }

    return body
}

function isPhpDemoReadiness(value: unknown): value is PhpDemoReadiness {
    if (typeof value !== 'object' || value === null) {
        return false
    }

    const data = value as Record<string, unknown>

    return (
        data.scenario_id === 'php2shell-lab' &&
        data.asset_id === 'demo-php-app' &&
        (data.readiness === 'not_configured' || data.readiness === 'configured') &&
        typeof data.execution_enabled === 'boolean' &&
        (data.readiness === 'configured') === data.execution_enabled &&
        typeof data.poc_revision === 'string' &&
        /^[0-9a-f]{40}$/.test(data.poc_revision)
    )
}

export async function getPhpDemoReadiness(): Promise<PhpDemoReadiness> {
    const body = await request<unknown>('/demos/php/readiness')

    if (!isPhpDemoReadiness(body)) {
        throw new Error('Server returned an invalid PHP demo readiness response.')
    }

    return body
}

function isPhpLabHealth(value: unknown): value is PhpLabHealth {
    if (typeof value !== 'object' || value === null) return false

    const data = value as Record<string, unknown>

    if (data.status === 'unavailable') {
        return (
            !('observation' in data) &&
            (
                data.reason === 'unreachable' ||
                data.reason === 'timeout' ||
                data.reason === 'invalid_response'
            )
        )
    }

    if (
        data.status !== 'available' ||
        'reason' in data ||
        typeof data.observation !== 'object' ||
        data.observation === null
    ) {
        return false
    }

    const observation = data.observation as Record<string, unknown>

    return (
        observation.fixture_id === 'prohori-php-health' &&
        typeof observation.php_version === 'string' &&
        observation.php_version.length <= 40 &&
        /^[0-9]+\.[0-9]+\.[0-9]+[A-Za-z0-9.+~-]*$/.test(
            observation.php_version,
        ) &&
        observation.sapi === 'cli-server' &&
        typeof observation.architecture === 'string' &&
        /^[A-Za-z0-9_-]{1,32}$/.test(observation.architecture)
    )
}

export async function getPhpLabHealth(): Promise<PhpLabHealth> {
    const body = await request<unknown>('/demos/php/lab-health')

    if (!isPhpLabHealth(body)) {
        throw new Error('Server returned an invalid PHP lab health response.')
    }

    return body
}

export async function getPhpPocCompatibility(): Promise<PhpPocCompatibility> {
    const body = await request<unknown>('/demos/php/poc-compatibility')

    if (typeof body !== 'object' || body === null) {
        throw new Error('Server returned an invalid PoC compatibility response.')
    }

    const data = body as Record<string, unknown>
    if (
        data.profile != 'bookworm' ||
        data.expected_architecture !== 'linux/amd64' ||
        data.expected_distribution !== 'debian:bookworm-slim' ||
        data.observed_architecture !== 'linux/amd64' ||
        data.observed_distribution !== 'debian:trixie-slim' ||
        data.observed_manifest_digest !==
            'sha256:b0ae0e0d4a3b7f0e800017482752b94f58ab049f2d7fcd108e5452afce3f50d1' ||
        data.status !== 'mismatch' ||
        data.reason !== 'base_distribution_differs' ||
        data.execution_enabled !== false
    ) {
        throw new Error('Server returned an invalid PoC compatibility response.')
    }

    return data as unknown as PhpPocCompatibility
}

export async function getPhpBookwormStatus(): Promise<PhpBookwormStatus> {
    const body = await request<unknown>('/demos/php/bookworm-status')

    if (typeof body !=='object' || body === null) {
        throw new Error('Invalid Bookworm status response.')
    }

    const data = body as Record<string, unknown>

    if (data.status === 'unavailable') {
        if (
            data.reason === 'unreachable' ||
            data.reason === 'timeout' ||
            data.reason === 'invalid_response'
        ) {
            return {
                status: 'unavailable',
                reason: data.reason,
            }
        }
    }

    if (
        data.status === 'available' &&
        typeof data.profile_match === 'boolean' &&
        typeof data.observation === 'object' &&
        data.observation !== null
    ) {
        const observation = data.observation as Record<string, unknown>

        if (
            observation.fixture_id === 'prohori-php-bookworm' &&
            typeof observation.php_version === 'string' &&
            typeof observation.sapi === 'string' &&
            typeof observation.architecture === 'string' &&
            typeof observation.distribution_id === 'string' &&
            typeof observation.distribution_version === 'string' &&
            typeof observation.apache_version === 'string' &&
            typeof observation.prefork_loaded === 'boolean' &&
            typeof observation.memory_limit === 'string' &&
            typeof observation.max_input_vars === 'string' &&
            typeof observation.session_upload_progress_enabled === 'boolean'
        ) {
            return {
                status: 'available',
                profile_match: data.profile_match,
                observation: observation as unknown as PhpBookwormObservation
            }
        }
    }

    throw new Error('Invalid Bookworm status response.')
}

const cozybearPath = "/demos/php/cve-2026-109618/cozybear"

export async function getCozybearReadinss(): Promise<PhpCozybearReadiness> {
    const body = await request<unknown>(`${cozybearPath}/readiness`)

    if (typeof body !== 'object' || body === null) {
        throw new Error("Invalid Cozybear readiness response.")
    }

    const data = body as Record<string, unknown>
    if (
        data.cve_id !== 'CVE-2026-109618' ||
        data.poc_id !== 'cozybear' ||
        typeof data.poc_revision !== 'string' ||
        !/^[0-9a-f]{40}$/.test(data.poc_revision) ||
        (data.readiness !== 'configured' &&
         data.readiness !== 'not_configured') ||
        typeof data.execution_enabled !== 'boolean' ||
        (data.readiness === 'configured') !== data.execution_enabled
    ) {
        throw new Error('Invalid Cozybear readiness response.')
    }

    return data as unknown as PhpCozybearReadiness
}

export async function getCozybearTargetStatus(): Promise<PhpCozybearTargetStatus> {
    const body = await request<unknown>(`${cozybearPath}/target-status`)

    if (typeof body !== 'object' || body === null) {
        throw new Error('Invalid Cozybear target response.')
    }
    const data = body as Record<string, unknown>
    if (data.status === 'available') {
        return {
            status: 'available',
        }
    }
    if (
        data.status === 'unavailable' &&
            (data.reason === 'unavailable' ||
            data.reason === 'timeout' ||
            data.reason === 'invalid_response')
    ) {
        return {
            status: 'unavailable',
            reason: data.reason,
        }
    }

    throw new Error('Invalid Cozybear target response.')
}

function isRecord(value: unknown): value is Record<string, unknown> {
    return typeof value === 'object' && value !== null
}

export async function getPoCCandidates(): Promise<DiscoveryReview> {
    const body = await request<unknown>('/red/poc-candidates')

    if (!isRecord(body) || !isRecord(body.exposure)) {
        throw new Error('Invalid PoC discovery response.')
    }

    const exposure = body.exposure
    if (
        exposure.asset_id !== 'demo-php-app' ||
        exposure.cve_id !== 'CVE-2026-109618' ||
        typeof exposure.component !== 'string' ||
        typeof exposure.version !== 'string' ||
        typeof exposure.evidence_id !== 'string'||
        typeof body.search_complete !== 'boolean' ||
        typeof body.captured_at !== 'string' ||
        !/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(
            body.captured_at,
        ) ||
        Number.isNaN(Date.parse(body.captured_at)) ||
        typeof body.snapshot_sha256 !== 'string' ||
        !/^[0-9a-f]{64}$/.test(body.snapshot_sha256) ||
        !Array.isArray(body.proposals)

    ) {
        throw new Error('Invalid PoC discovery response.')
    }
    const valid = body.proposals.every((value: unknown) => {
        if (!isRecord(value) || !isRecord(value.candidate)) return false
        const candidate = value.candidate
        return (
            typeof value.proposal_id === 'string' &&
            /^[0-9a-f]{64}$/.test(value.proposal_id) &&
            value.asset_id === exposure.asset_id &&
            value.cve_id === exposure.cve_id &&
            value.exposure_evidence_id === exposure.evidence_id &&
            value.status === 'review_required' &&
            candidate.cve_id === exposure.cve_id &&
            candidate.source === 'github_repository_search' &&
            typeof candidate.repository === 'string' &&
            /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(
                candidate.repository,
            ) &&
            candidate.source_url ===
                `https://github.com/${candidate.repository}`
        )
    })

    if (!valid) {
        throw new Error('Invalid PoC discovery response.')
    }

    return body as unknown as DiscoveryReview
}

export function createRunFromDiscovery(selection: {
    proposal_id: string
    snapshot_sha256: string
}): Promise<RunResponse> {
    return post('/red/poc-candidates/run', selection)
}
