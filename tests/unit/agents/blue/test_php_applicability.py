from prohori_ai.agents.blue.php_applicability import (
    BluePhpAgent,
    VerifiedPhpProfile,
)
from prohori_ai.application.demo_exposures import demo_php_exposure
from prohori_ai.application.demo_inventory import demo_assets
from prohori_ai.domain.lab_differential import LabDifferentialResult


def confirmed_lab() -> LabDifferentialResult:
    return LabDifferentialResult(
        status="success",
        reason="lab_differential_confirmed",
        proof="uid=33(www-data) gid=33(www-data)",
        vulnerable_proof_observed=True,
        fixed_proof_observed=False,
        fixed_healthy=True,
        output_sha256="a" * 64,
    )


def test_confirmed_lab_does_not_confirm_unverified_asset() -> None:
    asset = next(item for item in demo_assets() if item.asset_id == "demo-php-app")
    assessment = BluePhpAgent().assess(
        asset=asset,
        exposure=demo_php_exposure(),
        result=confirmed_lab(),
    )

    assert assessment.lab_status == "confirmed"
    assert assessment.asset_status == "unverified"


def test_matching_trusted_profiles_is_still_an_asset_candidates() -> None:
    asset = next(item for item in demo_assets() if item.asset_id == "demo-php-app")
    assessment = BluePhpAgent().assess(
        asset=asset,
        exposure=demo_php_exposure(),
        result=confirmed_lab(),
        profile=VerifiedPhpProfile(
            asset_id="demo-php-app",
            php_version="8.4.26",
            sapi="apache2handler",
            relevant_configuration_verified=True,
            evidence_id="scanner-profile-1",
        ),
    )

    assert assessment.lab_status == "confirmed"
    assert assessment.asset_status == "candidate"
