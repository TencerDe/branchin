
import random

from apps.core.events.broker import MessageBroker
from apps.core.events.factory import event_envelope_from_outbox
from apps.core.events.serializer import serialize_event
from apps.core.models import OutboxEvent
from apps.core.services.outbox import (
    OutboxClaimLost,
    claim_outbox_events,
    mark_outbox_event_published,
    record_outbox_publish_failure,
)


def calculate_retry_delay(attempt_number: int) -> int:
    base_delay = min(2 ** (attempt_number - 1), 300)
    jitter = random.uniform(0.5, 1.5)

    return int(base_delay * jitter)


def publish_pending_events(
    *,
    publisher_id,
    broker: MessageBroker,
    batch_size=20,
    lease_seconds=60,
    max_attempts=8,
):
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")

    claims = claim_outbox_events(
        publisher_id=publisher_id,
        batch_size=batch_size,
        lease_seconds=lease_seconds,
    )

    results = {
        "claimed": len(claims),
        "published": 0,
        "failed": 0,
        "claim_lost": 0,
        "dead_lettered": 0,
    }

    for claim in claims:
        event_id = claim["event_id"]
        claim_token = claim["claim_token"]

        try:
            event = OutboxEvent.objects.get(
                id=event_id,
                claimed_by=publisher_id,
                claim_token=claim_token,
                published_at__isnull=True,
                dead_lettered_at__isnull=True,
            )

            envelope = event_envelope_from_outbox(event)
            message_body = serialize_event(envelope)

            broker.publish(
                message_id=str(event.id),
                body=message_body,
            )

            mark_outbox_event_published(
                event_id=event_id,
                publisher_id=publisher_id,
                claim_token=claim_token,
            )

            results["published"] += 1

        except OutboxClaimLost:
            results["claim_lost"] += 1

        except Exception as exc:
            attempt_number = 1

            try:
                current_event = OutboxEvent.objects.get(
                    id=event_id
                )
                attempt_number = current_event.publish_attempts + 1
            except OutboxEvent.DoesNotExist:
                pass

            retry_delay = calculate_retry_delay(attempt_number)

            try:
                failed_event = record_outbox_publish_failure(
                    event_id=event_id,
                    publisher_id=publisher_id,
                    claim_token=claim_token,
                    error_message=(
                        f"{type(exc).__name__}: publication failed"
                    ),
                    retry_delay_seconds=retry_delay,
                    max_attempts=max_attempts,
                )

                results["failed"] += 1

                if failed_event.dead_lettered_at is not None:
                    results["dead_lettered"] += 1

            except OutboxClaimLost:
                results["claim_lost"] += 1

    return results
