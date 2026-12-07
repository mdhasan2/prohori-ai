from prohori_ai.domain.php_demo import PhpValidationResult


class LabDifferentialResult(PhpValidationResult):
    vulnerable_proof_observed: bool | None = None
    fixed_proof_observed: bool | None = None
    fixed_healthy: bool | None = None
    output_sha256: str | None = None
