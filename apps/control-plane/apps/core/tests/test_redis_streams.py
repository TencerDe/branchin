
from unittest.mock import Mock

from django.test import SimpleTestCase, override_settings

from apps.core.brokers.redis_streams import RedisStreamsBroker


class RedisStreamsBrokerTests(SimpleTestCase):

    def setUp(self):
        self.redis_client = Mock()

        self.broker = RedisStreamsBroker(
            stream_name="branchin:events",
            redis_client=self.redis_client,
        )

    def test_publish_calls_xadd(self):
        self.redis_client.xadd.return_value = "1710000000000-0"

        result = self.broker.publish(
            message_id="event-123",
            body='{"event_type":"test.event"}',
        )

        self.redis_client.xadd.assert_called_once_with(
            "branchin:events",
            {
                "message_id": "event-123",
                "body": '{"event_type":"test.event"}',
            },
        )

        self.assertEqual(result, "1710000000000-0")

    def test_publish_rejects_empty_message_id(self):
        with self.assertRaises(ValueError):
            self.broker.publish(
                message_id="",
                body="{}",
            )

        self.redis_client.xadd.assert_not_called()

    def test_publish_rejects_empty_body(self):
        with self.assertRaises(ValueError):
            self.broker.publish(
                message_id="event-123",
                body="",
            )

        self.redis_client.xadd.assert_not_called()

    def test_redis_failure_propagates(self):
        self.redis_client.xadd.side_effect = ConnectionError(
            "Redis unavailable"
        )

        with self.assertRaises(ConnectionError):
            self.broker.publish(
                message_id="event-123",
                body="{}",
            )
