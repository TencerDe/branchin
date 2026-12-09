
import uuid

from django.test import TransactionTestCase
from django.utils import timezone
from django.conf import settings
from redis import Redis

from apps.core.models import OutboxEvent, ConsumerInbox
from apps.core.brokers.redis_streams import RedisStreamsBroker
from apps.core.brokers.redis_consumer import RedisStreamsConsumer
from apps.core.services.publisher import publish_pending_events
from apps.core.services.redis_consumer import (
    EventConsumer,
    EventHandlerRegistry,)
from unittest.mock import patch


class EventPipelineIntegrationTests(TransactionTestCase):

    def setUp(self):
        self.stream_name = f"branchin:test:{uuid.uuid4().hex}"
        self.group_name = f"test-group-{uuid.uuid4().hex}"
        self.consumer_name = "integration-test-consumer"

        self.redis = Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
        )

        self.stream_consumer = RedisStreamsConsumer(
            stream_name=self.stream_name,
            group_name=self.group_name,
            redis_client=self.redis,
        )

        self.stream_consumer.ensure_group()

        self.broker = RedisStreamsBroker(
            stream_name=self.stream_name,
            redis_client=self.redis,
        )

        self.publisher_id = uuid.uuid4()

        self.handler_calls = []

        self.registry = EventHandlerRegistry()
        self.registry.register(
            "integration.test",
            self.handle_event,
        )

        self.consumer = EventConsumer(
            consumer_name=self.consumer_name,
            registry=self.registry,
            stream_consumer=self.stream_consumer,
        )

    def tearDown(self):
        self.redis.delete(self.stream_name)
        self.redis.close()

    def handle_event(self, event):
        self.handler_calls.append(event.id)

    def create_outbox_event(self):
        return OutboxEvent.objects.create(
            event_type="integration.test",
            schema_version=1,
            aggregate_type="IntegrationTest",
            aggregate_id=uuid.uuid4(),
            sequence=1,
            payload={"message": "pipeline test"},
            occurred_at=timezone.now(),
        )

    def test_complete_event_pipeline(self):
        event = self.create_outbox_event()

        publish_result = publish_pending_events(
            publisher_id=self.publisher_id,
            broker=self.broker,
            batch_size=10,
        )

        self.assertEqual(publish_result["published"], 1)
        self.assertEqual(publish_result["failed"], 0)

        event.refresh_from_db()
        self.assertIsNotNone(event.published_at)

        consume_result = self.consumer.process_batch(
            count=10,
            block_ms=100,
        )

        self.assertEqual(consume_result["received"], 1)
        self.assertEqual(consume_result["processed"], 1)
        self.assertEqual(consume_result["duplicates"], 0)
        self.assertEqual(consume_result["failed"], 0)

        self.assertEqual(
            ConsumerInbox.objects.filter(
                consumer_name=self.consumer_name,
                event_id=event.id,
            ).count(),
            1,
        )

        self.assertEqual(self.handler_calls, [event.id])

        pending = self.redis.xpending(
            self.stream_name,
            self.group_name,
        )

        self.assertEqual(pending["pending"], 0)

    
    def test_abandoned_pending_message_is_reclaimed_and_processed(self):
        event = self.create_outbox_event()

        publish_result = publish_pending_events(
            publisher_id=self.publisher_id,
            broker=self.broker,
            batch_size=10,
        )

        self.assertEqual(publish_result["published"], 1)

        # Simulate the original consumer receiving the message
        # but crashing before processing it.
        messages = self.stream_consumer.read_messages(
            consumer_name="crashed-consumer",
            count=10,
            block_ms=100,
        )

        self.assertEqual(len(messages), 1)

        # Another consumer reclaims the abandoned message.
        recovery_result = self.consumer.recover_pending(
            min_idle_ms=0,
            count=10,
        )

        self.assertEqual(recovery_result["received"], 1)
        self.assertEqual(recovery_result["processed"], 1)
        self.assertEqual(recovery_result["duplicates"], 0)
        self.assertEqual(recovery_result["failed"], 0)

        # Handler executes exactly once.
        self.assertEqual(self.handler_calls, [event.id])

        # Inbox record exists.
        self.assertEqual(
            ConsumerInbox.objects.filter(
                consumer_name=self.consumer_name,
                event_id=event.id,
            ).count(),
            1,
        )

        # No pending messages remain.
        pending = self.redis.xpending(
            self.stream_name,
            self.group_name,
        )

        self.assertEqual(pending["pending"], 0)

        


    def test_duplicate_delivery_does_not_repeat_handler(self):
        event = self.create_outbox_event()

        publish_result = publish_pending_events(
            publisher_id=self.publisher_id,
            broker=self.broker,
            batch_size=10,
        )

        self.assertEqual(publish_result["published"], 1)

        # Read the original Redis message.
        original_messages = self.redis.xrange(self.stream_name)

        self.assertEqual(len(original_messages), 1)

        _, original_fields = original_messages[0]

        # Publish the same logical event again with a new stream ID.
        self.broker.publish(
            message_id=original_fields["message_id"],
            body=original_fields["body"],
        )

        # Both deliveries should be processed by the consumer.
        result = self.consumer.process_batch(
            count=10,
            block_ms=100,
        )

        self.assertEqual(result["received"], 2)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["duplicates"], 1)
        self.assertEqual(result["failed"], 0)

        # The handler must execute only once.
        self.assertEqual(self.handler_calls, [event.id])

        # Only one inbox record should exist.
        self.assertEqual(
            ConsumerInbox.objects.filter(
                consumer_name=self.consumer_name,
                event_id=event.id,
            ).count(),
            1,
        )

        # Both Redis deliveries must be acknowledged.
        pending = self.redis.xpending(
            self.stream_name,
            self.group_name,
        )

        self.assertEqual(pending["pending"], 0)

    def test_handler_failure_rolls_back_inbox_and_leaves_message_pending(self):
        event = self.create_outbox_event()

        def failing_handler(event):
            raise RuntimeError("Simulated handler failure")

        self.registry.register(
            "integration.failure",
            failing_handler,
        )

        event.event_type = "integration.failure"
        event.save(update_fields=["event_type"])

        publish_result = publish_pending_events(
            publisher_id=self.publisher_id,
            broker=self.broker,
            batch_size=10,
        )

        self.assertEqual(publish_result["published"], 1)

        consume_result = self.consumer.process_batch(
            count=10,
            block_ms=100,
        )

        self.assertEqual(consume_result["received"], 1)
        self.assertEqual(consume_result["processed"], 0)
        self.assertEqual(consume_result["failed"], 1)

        # The failed handler must not leave an inbox record.
        self.assertFalse(
            ConsumerInbox.objects.filter(
                consumer_name=self.consumer_name,
                event_id=event.id,
            ).exists()
        )

        # The Redis message must remain pending.
        pending = self.redis.xpending(
            self.stream_name,
            self.group_name,
        )

        self.assertEqual(pending["pending"], 1)

        # The successful handler must not have been called.
        self.assertEqual(self.handler_calls, [])
    def test_ack_failure_preserves_database_commit_and_allows_safe_redelivery(self):
        event = self.create_outbox_event()

        publish_result = publish_pending_events(
            publisher_id=self.publisher_id,
            broker=self.broker,
            batch_size=10,
        )

        self.assertEqual(publish_result["published"], 1)

        # Simulate Redis acknowledgement failure.
        with patch.object(
            self.stream_consumer,
            "acknowledge",
            side_effect=RuntimeError("Simulated Redis ACK failure"),
        ):
            first_result = self.consumer.process_batch(
                count=10,
                block_ms=100,
            )

        self.assertEqual(first_result["received"], 1)
        self.assertEqual(first_result["processed"], 0)
        self.assertEqual(first_result["failed"], 1)

        # Database processing must remain committed.
        self.assertTrue(
            ConsumerInbox.objects.filter(
                consumer_name=self.consumer_name,
                event_id=event.id,
            ).exists()
        )

        self.assertEqual(self.handler_calls, [event.id])

        # Redis must still have the unacknowledged message.
        pending = self.redis.xpending(
            self.stream_name,
            self.group_name,
        )

        self.assertEqual(pending["pending"], 1)

        # Recover and redeliver the pending message.
        recovery_result = self.consumer.recover_pending(
            min_idle_ms=0,
            count=10,
        )

        self.assertEqual(recovery_result["received"], 1)
        self.assertEqual(recovery_result["duplicates"], 1)
        self.assertEqual(recovery_result["failed"], 0)

        # The handler must not execute twice.
        self.assertEqual(self.handler_calls, [event.id])

        # The recovered message should now be acknowledged.
        pending = self.redis.xpending(
            self.stream_name,
            self.group_name,
        )

        self.assertEqual(pending["pending"], 0)

    def test_recovery_scans_multiple_batches(self):
        events = [
            self.create_outbox_event()
            for _ in range(3)
        ]

        publish_result = publish_pending_events(
            publisher_id=self.publisher_id,
            broker=self.broker,
            batch_size=10,
        )

        self.assertEqual(publish_result["published"], 3)

        # Simulate a crashed consumer receiving all three messages.
        messages = self.stream_consumer.read_messages(
            consumer_name="crashed-consumer",
            count=10,
            block_ms=100,
        )

        self.assertEqual(len(messages), 1)
        self.assertEqual(len(messages[0][1]), 3)

        # Recover using batches of one message.
        recovery_result = self.consumer.recover_pending(
            min_idle_ms=0,
            count=1,
            max_messages=3,
        )

        self.assertEqual(recovery_result["received"], 3)
        self.assertEqual(recovery_result["processed"], 3)
        self.assertEqual(recovery_result["duplicates"], 0)
        self.assertEqual(recovery_result["failed"], 0)

        self.assertEqual(len(self.handler_calls), 3)

        self.assertEqual(
            ConsumerInbox.objects.filter(
                consumer_name=self.consumer_name,
            ).count(),
            3,
        )

        pending = self.redis.xpending(
            self.stream_name,
            self.group_name,
        )

        self.assertEqual(pending["pending"], 0)
