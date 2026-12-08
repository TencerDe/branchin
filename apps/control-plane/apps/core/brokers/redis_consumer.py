from redis import Redis
from redis.exceptions import ResponseError
from django.conf import settings


class RedisStreamConsumer:
    def __init__(
            self,
            *,
            stream_name = "branchin.events",
            group_name = "branchin-workers",
            redis_client = None,
    ):
        self.stream_name = stream_name
        self.group_name = group_name
        self.redis = redis_client or Redis.from_url(
            settings.REDIS_URL,
            decode_responses = True,
            socket_connect_timeout = 5,
            socket_timeout = 5,
            health_check_interval = 30,
        )

    def ensure_group(self):
        try:
            self.redis.xgroup_create(
                name = self.stream_name,
                groupname = self.group_name,
                id = '0',
                mkstream = True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def read_messages(
            self,
            *,
            consumer_name,
            count = 10,
            block_ms = 5000,
    ): 
        if count < 1:
            raise ValueError("count must be postive")

        if block_ms < 1:
            raise ValueError("block_ms cannot be negative")

        return self.redis.xreadgroup(groupname=self.group_name,
                                     consumername=consumer_name,
                                     streams ={self.streams_name:">"},
                                     count=count,
                                     block=block_ms,)

    def acknowledge(self, message_stream_id):
        return self.redis.xack(
            self.stream_name,
            self.group_name,
            message_stream_id,
        )

    def reclaim_pending(
            self,
            *,
            consumer_name,
            min_idle_ms = 60000,
            start_id = "0-0",
            count = 10,
    ): 
        if min_idle_ms < 0:
            raise ValueError("min_idle_ms cannot be negative")

        if count < 1:
            raise ValueError("count must be positive")

        return self.redis.xautoclaim(
            name=self.stream_name,
            groupname=self.group_name,
            consumername=consumer_name,
            min_idle_time=min_idle_ms,
            start_id=start_id,
            count=count,
        )