"""Validated serialization contracts for domain records."""

from prohori_ai.domain.common import DomainModel


def serialize_domain[DomainT: DomainModel](model: DomainT) -> str:
    """Revalidate a domain record and serialize it as JSON."""
    validated = type(model).model_validate(model)

    return validated.model_dump_json(
        round_trip=True,
        warnings="error",
    )


def deserialize_domain[DomainT: DomainModel](
    model_type: type[DomainT],
    payload: str | bytes,
) -> DomainT:
    """Deserialize JSON into a validated domain record."""
    return model_type.model_validate_json(payload)


def round_trip_domain[DomainT: DomainModel](model: DomainT) -> DomainT:
    """Reconstruct a domain record through its JSON boundary."""
    return deserialize_domain(
        type(model),
        serialize_domain(model),
    )
