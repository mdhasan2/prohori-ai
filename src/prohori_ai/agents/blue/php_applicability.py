"""Assess what a differential lab result says about an inventory asset."""

from typing import Literal

from pydantic import Field

from prohori_ai.domain.common import DomainModel
from prohori_ai.domain.lab_differential import LabDifferentialResult
from prohori_ai.domain.poc_discovery import Exposure
from prohori_ai.domain.security_asset import SecurityAsset


class VerifiedPhpProfile(DomainModel):
    """Supplied only by a trusted inventory/scanner adapter, never the UI."""

    asset_id: str
    php_version: str
    sapi: str
    relevant_configuration_verified: bool
    evidence_id: str = Field(min_length=1)
    source: Literal["trusted_scanner"] = "trusted_scanner"


class BluePhpAssessment(DomainModel):
    asset_id: str
    cve_id: str
    lab_status: Literal["confirmed", "inconclusive"]
    asset_status: Literal[
        "unverified",
        "candidate",
        "version_mismatch",
    ]
    inventory_evidence_id: str
    profile_evidence_id: str | None = None
    lab_output_sha256: str | None = None
    summary: str


class BluePhpAgent:
    def assess(
        self,
        *,
        asset: SecurityAsset,
        exposure: Exposure,
        result: LabDifferentialResult,
        profile: VerifiedPhpProfile | None = None,
    ) -> BluePhpAssessment:
        if asset.asset_id != exposure.asset_id:
            raise ValueError("Exposure does not belong to this inventory asset")
        if profile is not None and profile.asset_id != asset.asset_id:
            raise ValueError("Verified profile belongs to another asset")

        lab_confirmed = (
            result.status == "success"
            and result.vulnerable_proof_observed is True
            and result.fixed_proof_observed is False
            and result.fixed_healthy is True
        )

        asset_status: Literal["unverified", "candidate", "version_mismatch"]

        if not lab_confirmed:
            asset_status = "unverified"
            summary = "The differential lab was inconclusive; asset status is unknown."
        elif profile is None:
            asset_status = "unverified"
            summary = (
                "The isolated lab reproduced the CVE. This synthetic "
                "inventory asset lacks verified PHP and configuration evidence."
            )
        elif profile.php_version != exposure.version:
            asset_status = "version_mismatch"
            summary = (
                "The isolated lab reproduced the CVE, but the verified "
                "asset PHP version differs from this exposure."
            )
        elif profile.sapi != "apache2handler" or not profile.relevant_configuration_verified:
            asset_status = "unverified"
            summary = (
                "The isolated lab reproduced the CVE; the asset's relevant "
                "PHP configuration is not verified as comparable."
            )
        else:
            asset_status = "candidate"
            summary = (
                "The isolated lab reproduced the CVE and the verified asset "
                "profile matches. Direct asset vulnerability remains unconfirmed."
            )
        return BluePhpAssessment(
            asset_id=asset.asset_id,
            cve_id=exposure.cve_id,
            lab_status="confirmed" if lab_confirmed else "inconclusive",
            asset_status=asset_status,
            inventory_evidence_id=exposure.evidence_id,
            profile_evidence_id=profile.evidence_id if profile else None,
            lab_output_sha256=result.output_sha256,
            summary=summary,
        )
