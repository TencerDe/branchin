#broker can accept a message with a unique message ID and serialized body. It should not know whether the implementation uses Redis, Celery or something else.

from typing import Protocol


class MessageBroker(Protocol):
    def publish(
        self,
        *,
        message_id: str,
        body: str,
    ) -> None:
        """
        Publish a message.

        Return only after the broker confirms acceptance.
        Raise an exception if publication fails.
        """
        ...