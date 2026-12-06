# This serializer has 2 responsibilities - 1. Converting an event envelope into JSON 2. Reconstruct an EventEnvelope from JSON


import json

from datetime import datetime, timezone
from uuid import UUID

from apps.core.events.envelope import EventEnvelope


class EventSerializationError(Exception):
    pass


def _format_datetime(value):
    if value is None:
        return None

    return (
        value.astimezone(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def serialize_event(event: EventEnvelope) -> str:
    if not isinstance(event, EventEnvelope):
        raise EventSerializationError(
            "Expected an EventEnvelope instance."
        )

    data = {
        "event_id": str(event.event_id),
        "event_type": event.event_type,
        "schema_version": event.schema_version,
        "occurred_at": _format_datetime(event.occurred_at),
        "published_at": _format_datetime(event.published_at),
        "aggregate_type": event.aggregate_type,
        "aggregate_id": str(event.aggregate_id),
        "organization_id": (
            str(event.organization_id)
            if event.organization_id else None
        ),
        "correlation_id": (
            str(event.correlation_id)
            if event.correlation_id else None
        ),
        "causation_id": (
            str(event.causation_id)
            if event.causation_id else None
        ),
        "sequence": event.sequence,
        "payload": event.payload,
    }

    try:
        return json.dumps(
            data,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise EventSerializationError(
            "Event contains data that cannot be serialized."
        ) from exc


def _parse_datetime(value, field_name):
    if not isinstance(value, str):
        raise EventSerializationError(
            f"{field_name} must be an ISO-8601 string."
        )

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise EventSerializationError(
            f"Invalid datetime in {field_name}."
        ) from exc

    if parsed.tzinfo is None:
        raise EventSerializationError(
            f"{field_name} must contain a timezone."
        )

    return parsed


def _parse_optional_uuid(value, field_name):
    if value is None:
        return None

    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise EventSerializationError(
            f"Invalid UUID in {field_name}."
        ) from exc


def deserialize_event(raw_data: str) -> EventEnvelope:
    try:
        data = json.loads(raw_data)
    except (json.JSONDecodeError, TypeError) as exc:
        raise EventSerializationError(
            "Invalid event JSON."
        ) from exc

    if not isinstance(data, dict):
        raise EventSerializationError(
            "Event JSON must contain an object."
        )

    try:
        event = EventEnvelope(
            event_id=UUID(str(data["event_id"])),
            event_type=data["event_type"],
            schema_version=data["schema_version"],
            occurred_at=_parse_datetime(
                data["occurred_at"], "occurred_at"
            ),
            published_at=(
                _parse_datetime(data["published_at"], "published_at")
                if data.get("published_at") is not None
                else None
            ),
            aggregate_type=data["aggregate_type"],
            aggregate_id=UUID(str(data["aggregate_id"])),
            organization_id=_parse_optional_uuid(
                data.get("organization_id"), "organization_id"
            ),
            correlation_id=_parse_optional_uuid(
                data.get("correlation_id"), "correlation_id"
            ),
            causation_id=_parse_optional_uuid(
                data.get("causation_id"), "causation_id"
            ),
            sequence=data["sequence"],
            payload=data["payload"],
        )

    except (KeyError, ValueError, TypeError) as exc:
        raise EventSerializationError(
            "Event envelope is missing required fields or contains invalid values."
        ) from exc

    return event
