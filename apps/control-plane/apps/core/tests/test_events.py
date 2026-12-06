#THESE TESTS VERIFIES THAT THE EVENT CONTRACT WORKS INDEPENDENTLY OF THE DATABASE

import json
import uuid

from datetime import datetime, timezone

from django.test import SimpleTestCase

from apps.core.events.envelope import EventEnvelope
from apps.core.events.serializer import (
    EventSerializationError,
    serialize_event,
    deserialize_event,
)


class EventEnvelopeTests(SimpleTestCase):

    def setUp(self):
        self.event = EventEnvelope(
            event_id=uuid.uuid4(),
            event_type="identity.email_verification.requested",
            schema_version=1,
            occurred_at=datetime.now(timezone.utc),
            aggregate_type="user",
            aggregate_id=uuid.uuid4(),
            sequence=1,
            payload={
                "email_delivery_id": str(uuid.uuid4())
            },
        )

    def test_event_serialization(self):
        serialized = serialize_event(self.event)

        self.assertIsInstance(serialized, str)

        data = json.loads(serialized)

        self.assertEqual(
            data["event_type"],
            "identity.email_verification.requested",
        )

        self.assertEqual(data["schema_version"], 1)
        self.assertIsNone(data["published_at"])

    def test_event_deserialization(self):
        serialized = serialize_event(self.event)

        restored = deserialize_event(serialized)

        self.assertEqual(restored.event_id, self.event.event_id)
        self.assertEqual(restored.event_type, self.event.event_type)
        self.assertEqual(
            restored.aggregate_id,
            self.event.aggregate_id,
        )
        self.assertEqual(restored.payload, self.event.payload)

    def test_event_round_trip(self):
        restored = deserialize_event(
            serialize_event(self.event)
        )

        self.assertEqual(restored, self.event)

    def test_optional_fields_remain_null(self):
        restored = deserialize_event(
            serialize_event(self.event)
        )

        self.assertIsNone(restored.organization_id)
        self.assertIsNone(restored.correlation_id)
        self.assertIsNone(restored.causation_id)
        self.assertIsNone(restored.published_at)

    def test_invalid_json_raises_exception(self):
        with self.assertRaises(EventSerializationError):
            deserialize_event("{invalid-json")

    def test_missing_required_field_raises_exception(self):
        data = json.loads(serialize_event(self.event))
        del data["event_id"]

        with self.assertRaises(EventSerializationError):
            deserialize_event(json.dumps(data))

    def test_invalid_uuid_raises_exception(self):
        data = json.loads(serialize_event(self.event))
        data["event_id"] = "not-a-uuid"

        with self.assertRaises(EventSerializationError):
            deserialize_event(json.dumps(data))

    def test_naive_datetime_is_rejected(self):
        with self.assertRaises(ValueError):
            EventEnvelope(
                event_id=uuid.uuid4(),
                event_type="test.event",
                schema_version=1,
                occurred_at=datetime.now(),
                aggregate_type="test",
                aggregate_id=uuid.uuid4(),
                sequence=1,
                payload={},
            )

    def test_non_dictionary_payload_is_rejected(self):
        with self.assertRaises(ValueError):
            EventEnvelope(
                event_id=uuid.uuid4(),
                event_type="test.event",
                schema_version=1,
                occurred_at=datetime.now(timezone.utc),
                aggregate_type="test",
                aggregate_id=uuid.uuid4(),
                sequence=1,
                payload="invalid",
            )

    def test_non_serializable_payload_is_rejected(self):
        event = EventEnvelope(
            event_id=uuid.uuid4(),
            event_type="test.event",
            schema_version=1,
            occurred_at=datetime.now(timezone.utc),
            aggregate_type="test",
            aggregate_id=uuid.uuid4(),
            sequence=1,
            payload={"invalid": object()},
        )

        with self.assertRaises(EventSerializationError):
            serialize_event(event)
