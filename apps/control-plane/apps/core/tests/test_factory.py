
import uuid

from datetime import timedelta
from django.test import TestCase
from django.utils import timezone

from apps.core.events.envelope import EventEnvelope
from apps.core.events.factory import event_envelope_from_outbox
from apps.core.models import OutboxEvent


class EventFactoryTests(TestCase):

    def setUp(self):
        self.organization_id = uuid.uuid4()
        self.correlation_id = uuid.uuid4()
        self.causation_id = uuid.uuid4()

        self.occurred_at = timezone.now()

        self.event = OutboxEvent.objects.create(
            event_type="identity.email_verification.requested",
            schema_version=1,
            aggregate_type="user",
            aggregate_id=uuid.uuid4(),
            organization_id=self.organization_id,
            correlation_id=self.correlation_id,
            causation_id=self.causation_id,
            sequence=1,
            payload={
                "email_delivery_id": str(uuid.uuid4())
            },
            occurred_at=self.occurred_at,
        )

    def test_factory_returns_event_envelope(self):
        envelope = event_envelope_from_outbox(self.event)

        self.assertIsInstance(envelope, EventEnvelope)

    def test_required_fields_are_mapped(self):
        envelope = event_envelope_from_outbox(self.event)

        self.assertEqual(envelope.event_id, self.event.id)
        self.assertEqual(envelope.event_type, self.event.event_type)
        self.assertEqual(
            envelope.schema_version,
            self.event.schema_version,
        )
        self.assertEqual(
            envelope.occurred_at,
            self.event.occurred_at,
        )
        self.assertEqual(
            envelope.aggregate_type,
            self.event.aggregate_type,
        )
        self.assertEqual(
            envelope.aggregate_id,
            self.event.aggregate_id,
        )
        self.assertEqual(envelope.sequence, self.event.sequence)
        self.assertEqual(envelope.payload, self.event.payload)

    def test_optional_fields_are_mapped(self):
        envelope = event_envelope_from_outbox(self.event)

        self.assertEqual(
            envelope.organization_id,
            self.organization_id,
        )
        self.assertEqual(
            envelope.correlation_id,
            self.correlation_id,
        )
        self.assertEqual(
            envelope.causation_id,
            self.causation_id,
        )

    def test_published_at_remains_none(self):
        envelope = event_envelope_from_outbox(self.event)

        self.assertIsNone(envelope.published_at)

    def test_published_at_is_mapped_when_present(self):
        published_at = timezone.now()

        self.event.published_at = published_at
        self.event.save(update_fields=["published_at"])

        envelope = event_envelope_from_outbox(self.event)

        self.assertEqual(envelope.published_at, published_at)

    def test_factory_does_not_mutate_database_record(self):
        original_values = {
            "id": self.event.id,
            "event_type": self.event.event_type,
            "occurred_at": self.event.occurred_at,
            "aggregate_id": self.event.aggregate_id,
            "sequence": self.event.sequence,
            "payload": self.event.payload.copy(),
            "published_at": self.event.published_at,
        }

        event_envelope_from_outbox(self.event)

        self.event.refresh_from_db()

        self.assertEqual(self.event.id, original_values["id"])
        self.assertEqual(
            self.event.event_type,
            original_values["event_type"],
        )
        self.assertEqual(
            self.event.occurred_at,
            original_values["occurred_at"],
        )
        self.assertEqual(
            self.event.aggregate_id,
            original_values["aggregate_id"],
        )
        self.assertEqual(
            self.event.sequence,
            original_values["sequence"],
        )
        self.assertEqual(
            self.event.payload,
            original_values["payload"],
        )
        self.assertEqual(
            self.event.published_at,
            original_values["published_at"],
        )

    def test_factory_rejects_invalid_input(self):
        with self.assertRaises(TypeError):
            event_envelope_from_outbox("not-an-outbox-event")
