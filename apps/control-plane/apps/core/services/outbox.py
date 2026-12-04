import uuid
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from apps.core.models import OutboxEvent


def claim_outbox_events(
        *,
        publisher_id,
        batch_size = 20,
        lease_seconds = 60,
):
    if batch_size <1:
        raise ValueError("Batch_size must be greater than zero")
    if lease_seconds <1:
        raise ValueError("Lease_seconds must be greater than zero")

    now = timezone.now()
    claimed_events = []

    with transaction.atomic():
        events = list(
            OutboxEvent.objects
            .select_for_update(skip_locked=True)
            .filter(
                published_at__isnull = True,
                available_at__lte = now,

            )
            .filter(dead_lettered_at__isnull = True)
            .filter(
                Q(claimed_until__isnull = True)
                | Q(claimed_until__lte = now)
            )
            .order_by("available_at","created_at")[:batch_size]
        )    

        for event in events:
            claim_token = uuid.uuid4()

            event.claimed_by = publisher_id
            event.claim_token = claim_token
            event.claimed_until = now + timedelta(seconds = lease_seconds)
            event.save(update_fields=[
                "claimed_by","claim_token","claimed_until",
            ])

            claimed_events.append(
                {"event_id":event.id,
                 "event_type":event.event_type,
                 "schema_version":event.schema_version,
                 "aggregate_type":event.aggregate_type,
                 "aggregate_id":event.aggregate_id,
                 "sequence":event.sequence,
                 "payload":event.payload,
                 "claim_token":event.claim_token}
            )

        return claimed_events


class OutboxClaimLost(Exception):
    pass