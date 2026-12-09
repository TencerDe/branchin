
from apps.core.events.serializer import deserialize_event
from apps.core.services.consumer import process_outbox_event
from apps.core.brokers.redis_consumer import RedisStreamsConsumer


class UnknownEventHandler(Exception):
    pass


class InvalidStreamMessage(Exception):
    pass


class EventHandlerRegistry:

    def __init__(self):
        self._handlers = {}

    def register(self, event_type, handler):
        if event_type in self._handlers:
            raise ValueError(
                f"Handler already registered for {event_type}"
            )

        self._handlers[event_type] = handler

    def get(self, event_type):
        handler = self._handlers.get(event_type)

        if handler is None:
            raise UnknownEventHandler(
                f"No handler registered for {event_type}"
            )

        return handler


class EventConsumer:

    def __init__(
        self,
        *,
        consumer_name,
        registry: EventHandlerRegistry,
        stream_consumer=None,
    ):
        self.consumer_name = consumer_name
        self.registry = registry

        self.stream_consumer = (
            stream_consumer or RedisStreamsConsumer()
        )

    def process_message(self, message_stream_id, fields):
        message_id = fields.get("message_id")
        body = fields.get("body")

        if not message_id or not body:
            raise InvalidStreamMessage(
                "Message is missing required fields."
            )

        envelope = deserialize_event(body)

        if str(envelope.event_id) != message_id:
            raise InvalidStreamMessage(
                "Stream message ID does not match event ID."
            )

        handler = self.registry.get(envelope.event_type)

        processed = process_outbox_event(
            event_id=envelope.event_id,
            consumer_name=self.consumer_name,
            handler=handler,
        )

        # Acknowledge both newly processed and already processed
        # messages. The latter are safe duplicates.
        self.stream_consumer.acknowledge(message_stream_id)

        return {
            "stream_id": message_stream_id,
            "event_id": str(envelope.event_id),
            "processed": processed,
            "acknowledged": True,
        }

    def process_batch(self, *, count=10, block_ms=5000):
        messages = self.stream_consumer.read_messages(
            consumer_name=self.consumer_name,
            count=count,
            block_ms=block_ms,
        )

        results = {
            "received": 0,
            "processed": 0,
            "duplicates": 0,
            "failed": 0,
        }

        for _, stream_messages in messages:
            for message_stream_id, fields in stream_messages:
                results["received"] += 1

                try:
                    result = self.process_message(
                        message_stream_id,
                        fields,
                    )

                    if result["processed"]:
                        results["processed"] += 1
                    else:
                        results["duplicates"] += 1

                except Exception:
                    # Leave unacknowledged messages pending.
                    # They can be recovered or retried later.
                    results["failed"] += 1

        return results

    
    def recover_pending(
        self,
        *,
        min_idle_ms=60000,
        count=10,
        max_messages=100,
        start_id="0-0",
    ):
        if count < 1:
            raise ValueError("count must be positive")

        if max_messages < 1:
            raise ValueError("max_messages must be positive")

        next_id = start_id

        results = {
            "next_id": next_id,
            "received": 0,
            "processed": 0,
            "duplicates": 0,
            "failed": 0,
            "deleted": 0,
        }

        while True:
            remaining = max_messages - results["received"]

            if remaining <= 0:
                break

            batch_count = min(count, remaining)

            next_id, messages, deleted_ids = (
                self.stream_consumer.reclaim_pending(
                    consumer_name=self.consumer_name,
                    min_idle_ms=min_idle_ms,
                    start_id=next_id,
                    count=batch_count,
                )
            )

            results["deleted"] += len(deleted_ids)
            results["next_id"] = next_id

            for message_stream_id, fields in messages:
                results["received"] += 1

                try:
                    result = self.process_message(
                        message_stream_id,
                        fields,
                    )

                    if result["processed"]:
                        results["processed"] += 1
                    else:
                        results["duplicates"] += 1

                except Exception:
                    results["failed"] += 1

            if next_id == "0-0":
                break

        return results
