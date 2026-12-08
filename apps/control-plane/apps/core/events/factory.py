from apps.core.events.envelope import EventEnvelope
from apps.core.models import OutboxEvent


def event_envelope_from_outbox(
        outbox_event: OutboxEvent,
) -> EventEnvelope:
    if not isinstance(outbox_event, OutboxEvent):
        raise TypeError("Expected an OutboxEvent instance.")

    return EventEnvelope(
        event_id=outbox_event.id,
        event_type=outbox_event.event_type,
        schema_version=outbox_event.schema_version,
        occurred_at=outbox_event.occurred_at,
        aggregate_type=outbox_event.aggregate_type,
        aggregate_id=outbox_event.aggregate_id,
        sequence=outbox_event.sequence,
        payload=outbox_event.payload,
        published_at=outbox_event.published_at,
        organization_id=outbox_event.organization_id,
        correlation_id=outbox_event.correlation_id,
        causation_id=outbox_event.causation_id,
    )
