export type ApprovalGate = 'investigation' | 'validation'

export interface PendingApproval {
    gate: ApprovalGate
    binding: string
    asset_id: string
    operation: string
    proposal: Record<string, unknown> | null
}

export interface WorkflowState {
    status?: string
    hypothesis?: Record<string, unknown>
    proposal?: Record<string, unknown>
    evidence?: Record<string, unknown>[]
    finding?: Record<string, unknown>
    error?: string
    scenario_id?: 'path_traversal' | 'cozybear_php' | 'bookworm_php'
    blue_assessment?: BluePhpAssessment
    discovery_selection?: Record<string, string>
}

export interface RunResponse {
    run_id: string
    status: string
    pending_approval: PendingApproval | null
    state: WorkflowState
    stopped: boolean
}

export interface DecisionRequest {
    expected_gate: ApprovalGate
    expected_binding: string
    approved: boolean
}

export interface AuditEvent {
    id: number
    at: string
    action: string
    details: Record<string, unknown>
}

export interface HealthResponse {
    status: 'ok'
    access_mode: 'local_only'
    identity_mode: 'unconfigured'
}

export interface StopResponse {
    stopped: boolean
}

export const ASSET_TYPES = [
    'server',
    'application',
    'api',
    'container',
    'kubernetes_workload',
    'cloud_resource',
    'ai_agent',
] as const

export type AssetType = (typeof ASSET_TYPES)[number]

export const ASSET_ENVIRONMENTS = [
    'unknown',
    'lab',
    'development',
    'staging',
    'production',
] as const

export type AssetEnvironment = (typeof ASSET_ENVIRONMENTS)[number]

export const DATA_CLASSIFICATIONS = [
    'unknown',
    'public',
    'internal',
    'confidential',
    'restricted',
] as const

export type DataClassification = (typeof DATA_CLASSIFICATIONS)[number]

export const DISCOVERY_SOURCES = [
    'unknown',
    'demo_fixture',
] as const

export type DiscoverySource = (typeof DISCOVERY_SOURCES)[number]

export interface SecurityAsset {
    asset_id: string
    name: string
    asset_type: AssetType
    owner_team: string | null
    environment: AssetEnvironment
    data_classification: DataClassification
    discovery_source: DiscoverySource
    record_origin: 'synthetic'
    verification_state: 'unverified'
}

export interface PhpDemoReadiness {
    scenario_id: 'php2shell-lab'
    asset_id: 'demo-php-app'
    readiness: 'not_configured' | 'configured'
    execution_enabled: boolean
    poc_revision: string
}

export interface PhpLabObservation {
    fixture_id: 'prohori-php-health'
    php_version: string
    sapi: 'cli-server'
    architecture: string
}

export type PhpLabHealth =
    | {
        status: 'available'
        observation: PhpLabObservation
    }
    | {
        status: 'unavailable'
        reason: 'unreachable' | 'timeout' | 'invalid_response'
    }

export interface PhpPocCompatibility {
    profile: 'bookworm'
    expected_architecture: 'linux/amd64'
    expected_distribution: 'debian:bookworm-slim'
    observed_architecture: 'linux/amd64'
    observed_distribution: 'debian:trixie-slim'
    observed_manifest_digest:
        'sha256:b0ae0e0d4a3b7f0e800017482752b94f58ab049f2d7fcd108e5452afce3f50d1'
    status: 'mismatch'
    reason: 'base_distribution_differs'
    execution_enabled: false
}

export interface PhpBookwormObservation {
    fixture_id: 'prohori-php-bookworm'
    php_version: string
    sapi: string
    architecture: string
    distribution_id: string
    distribution_version: string
    apache_version: string
    prefork_loaded: boolean
    memory_limit: string
    max_input_vars: string
    session_upload_progress_enabled: boolean
}

export type PhpBookwormStatus =
    | {
        status: 'available'
        profile_match: boolean
        observation: PhpBookwormObservation
    }
    |{
        status: 'unavailable'
        reason: 'unreachable' | 'timeout' | 'invalid_response'
    }

export interface PhpValidationResult {
    status: 'success' | 'failed' | 'unavailable'
    reason: string
    proof: string | null
}

export interface PhpCozybearReadiness {
    cve_id: 'CVE-2026-109618'
    poc_id: 'cozybear'
    poc_revision: string
    readiness: 'configured' | 'not_configured'
    execution_enabled: boolean
}

export type PhpCozybearTargetStatus =
    | { status: 'available' }
    | {
        status: 'unavailable'
        reason: 'unavailable' | 'timeout' | 'invalid_response'
    }

export interface PoCCandidate {
    cve_id: string
    repository: string
    source_url: string
    source: 'github_repository_search'
}

export interface PoCReviewProposal {
    proposal_id: string
    asset_id: string
    cve_id: string
    exposure_evidence_id: string
    candidate: PoCCandidate
    status: 'review_required'
}

export interface DiscoveryReview {
    exposure: {
        asset_id: string
        cve_id: string
        component: string
        version: string
        evidence_id: string
    }
    proposals: PoCReviewProposal[]
    search_complete: boolean
    captured_at: string
    snapshot_sha256: string
}

export interface BluePhpAssessment {
    asset_id: string
    cve_id: string
    lab_status: 'confirmed' | 'inconclusive'
    asset_status: 'unverified' | 'candidate' | 'version_mismatch'
    inventory_evidence_id: string
    profile_evidence_id: string | null
    lab_output_sha256: string | null
    summary: string
}