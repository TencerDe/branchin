
import uuid

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.core.models import OutboxEvent
from apps.core.services.outbox import claim_outbox_events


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
