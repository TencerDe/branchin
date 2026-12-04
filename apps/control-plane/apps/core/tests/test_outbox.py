
import uuid

from unittest.mock import Mock
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from apps.core.models import OutboxEvent, ConsumerInbox
from apps.core.services.outbox import claim_outbox_events
from apps.core.services.consumer import (OutboxEventNotFound, process_outbox_event,)

class OutboxClaimTests(TestCase):

    def setUp(self):
        self.publisher_id = uuid.uuid4()

    def create_event(self, **overrides):
        data = {
            "event_type": "identity.email_verification.requested",
            "schema_version": 1,
            "aggregate_type": "user",
            "aggregate_id": uuid.uuid4(),
            "sequence": 1,
            "payload": {},
            "occurred_at": timezone.now(),
        }
        data.update(overrides)
        return OutboxEvent.objects.create(**data)

    def test_claims_pending_event(self):
        event = self.create_event()

        claimed = claim_outbox_events(
            publisher_id=self.publisher_id
        )

        self.assertEqual(len(claimed), 1)
        self.assertEqual(claimed[0]["event_id"], event.id)

        event.refresh_from_db()

        self.assertEqual(event.claimed_by, self.publisher_id)
        self.assertIsNotNone(event.claim_token)
        self.assertIsNotNone(event.claimed_until)

    def test_does_not_claim_published_event(self):
        self.create_event(published_at=timezone.now())

        claimed = claim_outbox_events(
            publisher_id=self.publisher_id
        )

        self.assertEqual(len(claimed), 0)

    def test_does_not_claim_event_with_active_lease(self):
        self.create_event(
            claimed_by=uuid.uuid4(),
            claim_token=uuid.uuid4(),
            claimed_until=timezone.now() + timedelta(minutes=5),
        )

        claimed = claim_outbox_events(
            publisher_id=self.publisher_id
        )

        self.assertEqual(len(claimed), 0)

    def test_reclaims_expired_lease(self):
        event = self.create_event(
            claimed_by=uuid.uuid4(),
            claim_token=uuid.uuid4(),
            claimed_until=timezone.now() - timedelta(minutes=1),
        )

        claimed = claim_outbox_events(
            publisher_id=self.publisher_id
        )

        self.assertEqual(len(claimed), 1)

        event.refresh_from_db()

        self.assertEqual(event.claimed_by, self.publisher_id)
        self.assertEqual(
            event.claim_token,
            claimed[0]["claim_token"],
        )
class ConsumerInboxTests(TestCase):

    def setUp(self):
        self.event = OutboxEvent.objects.create(
            event_type="identity.email_verification.requested",
            schema_version=1,
            aggregate_type="user",
            aggregate_id=uuid.uuid4(),
            sequence=1,
            payload={"email_delivery_id": str(uuid.uuid4())},
            occurred_at=timezone.now(),
        )

    def test_processes_event_once(self):
        handler = Mock()

        result = process_outbox_event(
            event_id=self.event.id,
            consumer_name="email_delivery",
            handler=handler,
        )

        self.assertTrue(result)
        handler.assert_called_once()

        self.assertTrue(
            ConsumerInbox.objects.filter(
                consumer_name="email_delivery",
                event_id=self.event.id,
            ).exists()
        )

    def test_skips_duplicate_event(self):
        handler = Mock()

        first_result = process_outbox_event(
            event_id=self.event.id,
            consumer_name="email_delivery",
            handler=handler,
        )

        second_result = process_outbox_event(
            event_id=self.event.id,
            consumer_name="email_delivery",
            handler=handler,
        )

        self.assertTrue(first_result)
        self.assertFalse(second_result)
        handler.assert_called_once()

        self.assertEqual(
            ConsumerInbox.objects.filter(
                consumer_name="email_delivery",
                event_id=self.event.id,
            ).count(),
            1,
        )

    def test_different_consumers_can_process_same_event(self):
        first_handler = Mock()
        second_handler = Mock()

        first_result = process_outbox_event(
            event_id=self.event.id,
            consumer_name="email_delivery",
            handler=first_handler,
        )

        second_result = process_outbox_event(
            event_id=self.event.id,
            consumer_name="audit_logger",
            handler=second_handler,
        )

        self.assertTrue(first_result)
        self.assertTrue(second_result)
        first_handler.assert_called_once()
        second_handler.assert_called_once()

    def test_handler_failure_rolls_back_inbox_record(self):
        def failing_handler(event):
            raise RuntimeError("Simulated processing failure")

        with self.assertRaises(RuntimeError):
            process_outbox_event(
                event_id=self.event.id,
                consumer_name="email_delivery",
                handler=failing_handler,
            )

        self.assertFalse(
            ConsumerInbox.objects.filter(
                consumer_name="email_delivery",
                event_id=self.event.id,
            ).exists()
        )

    def test_missing_event_raises_exception(self):
        with self.assertRaises(OutboxEventNotFound):
            process_outbox_event(
                event_id=uuid.uuid4(),
                consumer_name="email_delivery",
                handler=Mock(),
            )
