"""Deterministic hypothesis generation from trusted asset context."""

from hashlib import sha256

from prohori_ai.agents.red.models import (
    HypothesisKind,
    ObservedAsset,
    SecurityHypothesis,
)

_HYPOTHESIS_RULES: dict[
    str,
    tuple[HypothesisKind, str],
] = {
    "security_headers": (
        HypothesisKind.MISSING_SECURITY_HEADER,
        (
            "Trusted asset context identifies the service for a bounded "
            "security-header review. Passive evidence is required before "
            "validation can be proposed."
        ),
    ),
    "path_traversal": (
        HypothesisKind.PATH_TRAVERSAL,
        (
            "Trusted asset context identifies a bounded file-access review. "
            "Passive evidence is required before any traversal validation "
            "can be proposed."
        ),
    ),
    "php_upload_progress_rce": (
        HypothesisKind.PHP_UPLOAD_PROGRESS_RCE,
        (
            "Trusted asset context identifies the PHP service for a bounded "
            "upload-progress applicability review. A separately authorized "
            "validation is required before exploitability can be concluded."
        ),
    ),
}


class DeterministicHypothesisGenerator:
    """Generate typed hypothesis without granting authorization."""

    async def generate(
        self,
        asset: ObservedAsset,
    ) -> tuple[SecurityHypothesis, ...]:
        selected: dict[
            HypothesisKind,
            str,
        ] = {}

        for check in asset.allowed_checks:
            rule = _HYPOTHESIS_RULES.get(check)

            if rule is None:
                continue

            kind, rationale = rule
            selected[kind] = rationale

        return tuple(
            SecurityHypothesis(
                hypothesis_id=self._hypothesis_id(
                    asset.asset_id,
                    kind,
                ),
                asset_id=asset.asset_id,
                kind=kind,
                rationale=selected[kind],
            )
            for kind in sorted(
                selected,
                key=lambda item: item.value,
            )
        )

    @staticmethod
    def _hypothesis_id(
        asset_id: str,
        kind: HypothesisKind,
    ) -> str:
        identity = (f"{asset_id}|{kind.value}").encode()

        return sha256(identity).hexdigest()
