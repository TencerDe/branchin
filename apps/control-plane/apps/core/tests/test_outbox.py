
import uuid
import threading

from unittest.mock import Mock
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from apps.core.models import OutboxEvent, ConsumerInbox
from apps.core.services.outbox import (claim_outbox_events, OutboxClaimLost, mark_outbox_event_published, record_outbox_publish_failure)
from apps.core.services.consumer import (OutboxEventNotFound, process_outbox_event,)

from django.db import close_old_connections, transaction
from django.test import TransactionTestCase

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


class OutboxPublisherTests(TestCase):
    def setUp(self):
        self.publisher_id = uuid.uuid4()

        self.event = OutboxEvent.objects.create(
            event_type = "identity.email_verification.requested",
            schema_version = 1,
            aggregate_type = "user",
            aggregate_id = uuid.uuid4(),
            sequence = 1,
            payload = {
                "email_delivery_id":str(uuid.uuid4())
            },
            occurred_at = timezone.now(),
        )

    def claim_event(self):
        claimed = claim_outbox_events(
            publisher_id=self.publisher_id,
            batch_size=1,
            lease_seconds=60,
        )

        self.assertEqual(len(claimed), 1)
        return claimed[0]

    def test_successful_publication(self):
        claim = self.claim_event()

        result = mark_outbox_event_published(
            event_id=claim["event_id"],
            publisher_id=self.publisher_id,
            claim_token=claim["claim_token"],
        )

        self.event.refresh_from_db()

        self.assertIsNotNone(self.event.published_at)
        self.assertEqual(self.event.publish_attempts, 1)
        self.assertIsNone(self.event.claimed_by)
        self.assertIsNone(self.event.claim_token)
        self.assertIsNone(self.event.claimed_until)
        self.assertEqual(result.id, self.event.id)

    def test_failed_publication_schedules_retry(self):
        claim = self.claim_event()

        before = timezone.now()

        record_outbox_publish_failure(
            event_id=claim["event_id"],
            publisher_id=self.publisher_id,
            claim_token=claim["claim_token"],
            error_message="Temporary broker failure",
            retry_delay_seconds=60,
            max_attempts=5,
        )

        self.event.refresh_from_db()

        self.assertEqual(self.event.publish_attempts, 1)
        self.assertIsNone(self.event.dead_lettered_at)
        self.assertGreaterEqual(
            self.event.available_at,
            before + timedelta(seconds=60),
        )
        self.assertIsNone(self.event.claimed_by)
        self.assertIsNone(self.event.claim_token)
        self.assertIsNone(self.event.claimed_until)

    def test_max_attempts_dead_letters_event(self):
        claim = self.claim_event()

        record_outbox_publish_failure(
            event_id=claim["event_id"],
            publisher_id=self.publisher_id,
            claim_token=claim["claim_token"],
            error_message="Permanent broker failure",
            retry_delay_seconds=60,
            max_attempts=1,
        )

        self.event.refresh_from_db()

        self.assertEqual(self.event.publish_attempts, 1)
        self.assertIsNotNone(self.event.dead_lettered_at)
        self.assertIsNone(self.event.claimed_by)

        claimed = claim_outbox_events(
            publisher_id=uuid.uuid4(),
            batch_size=10,
            lease_seconds=60,
        )

        self.assertEqual(claimed, [])

    def test_stale_claim_cannot_publish_event(self):
        claim = self.claim_event()

        new_token = uuid.uuid4()
        new_publisher = uuid.uuid4()

        OutboxEvent.objects.filter(
            id=self.event.id
        ).update(
            claimed_by=new_publisher,
            claim_token=new_token,
            claimed_until=timezone.now() + timedelta(seconds=60),
        )

        with self.assertRaises(OutboxClaimLost):
            mark_outbox_event_published(
                event_id=claim["event_id"],
                publisher_id=self.publisher_id,
                claim_token=claim["claim_token"],
            )

    def test_stale_claim_cannot_record_failure(self):
        claim = self.claim_event()

        OutboxEvent.objects.filter(
            id=self.event.id
        ).update(
            claimed_by=uuid.uuid4(),
            claim_token=uuid.uuid4(),
            claimed_until=timezone.now() + timedelta(seconds=60),
        )

        with self.assertRaises(OutboxClaimLost):
            record_outbox_publish_failure(
                event_id=claim["event_id"],
                publisher_id=self.publisher_id,
                claim_token=claim["claim_token"],
                error_message="Old publisher failure",
                retry_delay_seconds=60,
                max_attempts=5,
            )



class ConcurrentOutboxClaimTests(TransactionTestCase):

    reset_sequences = True

    def setUp(self):
        self.publisher_a = uuid.uuid4()
        self.publisher_b = uuid.uuid4()

        self.event_a = OutboxEvent.objects.create(
            event_type="test.event.first",
            schema_version=1,
            aggregate_type="test",
            aggregate_id=uuid.uuid4(),
            sequence=1,
            payload={},
            occurred_at=timezone.now(),
        )

        self.event_b = OutboxEvent.objects.create(
            event_type="test.event.second",
            schema_version=1,
            aggregate_type="test",
            aggregate_id=uuid.uuid4(),
            sequence=1,
            payload={},
            occurred_at=timezone.now(),
        )

    def test_second_publisher_skips_locked_event(self):
        event_locked = threading.Event()
        release_lock = threading.Event()
        errors = []

        def publisher_a_transaction():
            close_old_connections()

            try:
                with transaction.atomic():
                    OutboxEvent.objects.select_for_update().get(
                        id=self.event_a.id
                    )

                    event_locked.set()

                    if not release_lock.wait(timeout=10):
                        raise TimeoutError("Lock release timed out")

            except Exception as exc:
                errors.append(exc)

            finally:
                close_old_connections()

        def publisher_b_transaction():
            close_old_connections()

            try:
                return claim_outbox_events(
                    publisher_id=self.publisher_b,
                    batch_size=1,
                    lease_seconds=60,
                )
            finally:
                close_old_connections()

        thread_a = threading.Thread(
            target=publisher_a_transaction
        )

        thread_a.start()

        try:
            self.assertTrue(
                event_locked.wait(timeout=10),
                "Publisher A did not acquire the row lock",
            )

            thread_b = threading.Thread(
                target=publisher_b_transaction
            )

            results = []

            def run_publisher_b():
                try:
                    results.extend(publisher_b_transaction())
                except Exception as exc:
                    errors.append(exc)

            thread_b = threading.Thread(
                target=run_publisher_b
            )

            thread_b.start()
            thread_b.join(timeout=10)

            self.assertFalse(
                thread_b.is_alive(),
                "Publisher B did not finish in time",
            )

        finally:
            release_lock.set()
            thread_a.join(timeout=10)

        self.assertFalse(thread_a.is_alive())
        self.assertEqual(errors, [])

        self.assertEqual(len(results), 1)

        self.assertEqual(
            results[0]["event_id"],
            self.event_b.id,
        )

        self.event_a.refresh_from_db()
        self.event_b.refresh_from_db()

        self.assertIsNone(self.event_a.claim_token)
        self.assertEqual(
            self.event_b.claimed_by,
            self.publisher_b,
        )


