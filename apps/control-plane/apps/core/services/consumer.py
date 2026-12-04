
from django.db import IntegrityError, transaction

from apps.core.models import ConsumerInbox, OutboxEvent


class OutboxEventNotFound(Exception):
    pass


def process_outbox_event(*, event_id, consumer_name, handler):
    """
    Process an outbox event exactly once per consumer,
    provided the handler's effects are transactional database operations.

    Returns:
        True: Event was processed.
        False: Event was already processed by this consumer.
    """

    with transaction.atomic():
        try:
            event = OutboxEvent.objects.get(id=event_id)
        except OutboxEvent.DoesNotExist:
            raise OutboxEventNotFound(
                f"Outbox event {event_id} does not exist."
            )

        try:
            with transaction.atomic():
                ConsumerInbox.objects.create(
                    consumer_name=consumer_name,
                    event_id=event.id,
                )
        except IntegrityError:
            already_processed = ConsumerInbox.objects.filter(
                consumer_name=consumer_name,
                event_id=event.id,
            ).exists()

            if already_processed:
                return False

            raise

        # Keep database effects inside this transaction.
        # If the handler fails, the inbox record also rolls back.
        handler(event)

        return True
