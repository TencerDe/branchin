from django.conf import settings
from redis import Redis


class RedisStreamsBroker:
    def __init__(self,
                 *, stream_name="branchin:events", redis_client=None):
        self.stream_name = stream_name

        self.redis = redis_client or Redis.from_url(
            settings.REDIS_URL,
            decode_responses = True,
            socket_connect_timeout=5,
            socket_timeout=5,
            health_check_interval=30,
        )
    def publish(self, *, message_id:str, body:str) -> str:
        if not message_id:
            raise ValueError("message_id cannot be empty")
        if not body:
            raise ValueError("Body cannot be empty")

        stream_id = self.redis.xadd(
            self.stream_name,{
                "message_id":message_id,
                "body": body,
            }
        )
        return stream_id
