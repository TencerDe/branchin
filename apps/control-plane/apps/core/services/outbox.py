import uuid
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from apps.core.models import OutboxEvent


class OutboxClaimLost(Exception):
    """Raised when a publisher attempts to use an invalid or stale claim."""
    pass


def claim_outbox_events(
    *,
    publisher_id,
    batch_size=20,
    lease_seconds=60,
):
    if batch_size < 1:
        raise ValueError("batch_size must be greater than zero")

    if lease_seconds < 1:
        raise ValueError("lease_seconds must be greater than zero")

    claimed_events = []

    with transaction.atomic():
        now = timezone.now()

        events = list(
            OutboxEvent.objects
            .select_for_update(skip_locked=True)
            .filter(
                published_at__isnull=True,
                dead_lettered_at__isnull=True,
                available_at__lte=now,
            )
            .filter(
                Q(claimed_until__isnull=True)
                | Q(claimed_until__lte=now)
            )
            .order_by("available_at", "created_at")[:batch_size]
        )

        for event in events:
            claim_token = uuid.uuid4()

            event.claimed_by = publisher_id
            event.claim_token = claim_token
            event.claimed_until = now + timedelta(
                seconds=lease_seconds
            )

            event.save(
                update_fields=[
                    "claimed_by",
                    "claim_token",  
                    "claimed_until",
                ]
            )

            claimed_events.append({
                "event_id": event.id,
                "event_type": event.event_type,
                "schema_version": event.schema_version,
                "aggregate_type": event.aggregate_type,
                "aggregate_id": event.aggregate_id,
                "sequence": event.sequence,
                "payload": event.payload,
                "claim_token": claim_token,
            })

    return claimed_events


def _get_claimed_event(
    *,
    event_id,
    publisher_id,
    claim_token,
):
    try:
        return OutboxEvent.objects.select_for_update().get(
            id=event_id,
            claimed_by=publisher_id,
            claim_token=claim_token,
            published_at__isnull=True,
            dead_lettered_at__isnull=True,
        )

    except OutboxEvent.DoesNotExist:
        raise OutboxClaimLost(
            "The event claim is no longer valid."
        )


@transaction.atomic
def mark_outbox_event_published(
    *,
    event_id,
    publisher_id,
    claim_token,
):
    event = _get_claimed_event(
        event_id=event_id,
        publisher_id=publisher_id,
        claim_token=claim_token,
    )

    event.published_at = timezone.now()
    event.claimed_by = None
    event.claim_token = None
    event.claimed_until = None
    event.last_error = None
    event.publish_attempts += 1
    
    event.save(
        update_fields=[
            "published_at",
            "claimed_by",
            "claim_token",
            "claimed_until",
            "last_error",
            "publish_attempts"
        ]
    )

    return event


@transaction.atomic
def record_outbox_publish_failure(
    *,
    event_id,
    publisher_id,
    claim_token,
    error_message,
    retry_delay_seconds,
    max_attempts,
):
    if retry_delay_seconds < 0:
        raise ValueError(
            "retry_delay_seconds cannot be negative"
        )

    if max_attempts < 1:
        raise ValueError(
            "max_attempts must be at least 1"
        )

    event = _get_claimed_event(
        event_id=event_id,
        publisher_id=publisher_id,
        claim_token=claim_token,
    )

    event.publish_attempts += 1
    event.last_error = str(error_message)[:2000]

    if event.publish_attempts >= max_attempts:
        event.dead_lettered_at = timezone.now()
    else:
        event.available_at = timezone.now() + timedelta(
            seconds=retry_delay_seconds
        )

    event.claimed_by = None
    event.claim_token = None
    event.claimed_until = None

    event.save(
        update_fields=[
            "publish_attempts",
            "last_error",
            "dead_lettered_at",
            "available_at",
            "claimed_by",
            "claim_token",
            "claimed_until",
        ]
    )

    return event
