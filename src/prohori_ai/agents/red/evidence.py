from prohori_ai.agents.red.models import (
    EvidenceKind,
    EvidenceRecord,
    SecurityHypothesis,
)
from prohori_ai.agents.red.ports import PassiveEvidencePort

_PASSIVE_EVIDENCE_KINDS = frozenset(
    {
        EvidenceKind.PASSIVE_HTTP_METADATA,
        EvidenceKind.PASSIVE_HTTP_CONTENT,
    }
)


def validate_passive_evidence(
    *,
    asset_id: str,
    hypothesis: SecurityHypothesis,
    evidence: tuple[EvidenceRecord, ...],
) -> tuple[EvidenceRecord, ...]:
    """Validate and order evidence from an untrusted tool boundary."""

    if hypothesis.asset_id != asset_id:
        raise ValueError(
            "Hypothesis asset does not match requested asset",
        )

    seen_ids: set[str] = set()
    validated: list[EvidenceRecord] = []

    for item in evidence:
        if item.asset_id != asset_id:
            raise ValueError(
                "Passive evidence belongs to a different asset",
            )

        if item.hypothesis_id != hypothesis.hypothesis_id:
            raise ValueError(
                "Passive evidence belongs to a different hypothesis",
            )

        if item.kind not in _PASSIVE_EVIDENCE_KINDS:
            raise ValueError(
                "Passive evidence contains an active result",
            )

        if item.evidence_id in seen_ids:
            raise ValueError(
                "Passive evidence contains duplicate identifiers",
            )

        if item.collector == "unspecified":
            raise ValueError(
                "Passive evidence collector is unspecified",
            )

        if item.content_sha256 is None:
            raise ValueError(
                "Passive evidence content digest is missing",
            )

        seen_ids.add(item.evidence_id)
        validated.append(item)

    return tuple(
        sorted(
            validated,
            key=lambda item: item.evidence_id,
        )
    )


async def collect_passive_evidence(
    evidence_port: PassiveEvidencePort,
    *,
    asset_id: str,
    hypothesis: SecurityHypothesis,
) -> tuple[EvidenceRecord, ...]:
    """Collect evidence, then validate the complete returned boundary."""

    if hypothesis.asset_id != asset_id:
        raise ValueError(
            "Hypothesis asset does not match requested asset",
        )

    evidence = await evidence_port.collect(
        asset_id=asset_id,
        hypothesis=hypothesis,
    )

    return validate_passive_evidence(
        asset_id=asset_id,
        hypothesis=hypothesis,
        evidence=evidence,
    )
