from django.db import models
import uuid
from django.db.models import Q
from django.conf import settings
from django.utils import timezone

# Create your models here.

class OutboxEvent(models.Model):

    id = models.UUIDField(
        primary_key = True,
        default=uuid.uuid4,
        editable=False
    )

    event_type = models.CharField(max_length=150)
    schema_version = models.PositiveSmallIntegerField(default=1)
    aggregate_type = models.CharField(max_length=100)
    aggregate_id = models.UUIDField()
    organization_id = models.UUIDField(
        null = True,
        blank = True
    )

    sequence = models.PositiveBigIntegerField(default=1)

    correlation_id = models.UUIDField(
        null= True,
        blank=True
    )

    causation_id = models.UUIDField(
        null=True,
        blank=True
    )

    payload = models.JSONField(default=dict)
    occurred_at = models.DateTimeField()
    published_at = models.DateTimeField(
        null=True,
        blank = True
    )

    publish_attempts = models.PositiveIntegerField(default=0)

    last_error = models.TextField(
        null = True,
        blank = True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    claimed_by = models.UUIDField(
        null = True, 
        blank = True
    )

    claim_token = models.UUIDField(
        null = True,
        blank = True
    )

    claimed_until = models.DateTimeField(
        null = True,
        blank = True
    )

    available_at = models.DateTimeField(
        default = timezone.now
    )

    dead_lettered_at = models.DateTimeField(
        null = True,
        blank = True,
        default = None,
    )


    class Meta:
        db_table = "outbox_events"
        ordering = ['created_at']
        indexes = [
            models.Index(
                fields=["created_at"],
                condition=Q(published_at__isnull=True),
                name="outbox_pending_created_idx"
            ),
            models.Index(
                fields=["aggregate_type", "aggregate_id", "sequence"],
                name="outbox_aggregate_seq_idx"
            ),
        ]

    def __str__(self):
        return f"{self.event_type}  ({self.id})"

class EmailDelivery(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        EXPIRED = "expired", "Expired"

    id = models.UUIDField(
        primary_key=True, 
        default = uuid.uuid4,
        editable = False
    )


    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete = models.CASCADE,
        related_name = "email_deliveries"
    )

    encrypted_token = models.BinaryField()

    status = models.CharField(
        max_length=20,
        choices = Status.choices,
        default = Status.PENDING  
    )

    attempts = models.PositiveIntegerField(default = 0)
    expires_at = models.DateTimeField()
    delivered_at = models.DateTimeField(
        null = True,
        blank = True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "email_deliveries"
        indexes = [
            models.Index(
                fields = ["status", "expires_at"],
                name = "email_delivery_status_exp_idx"
            )
        ]

        def __str__(self):
            return f"Email delivery {self.id} ({self.status})"


class ConsumerInbox(models.Model):
    id = models.UUIDField(
        primary_key = True,
        default = uuid.uuid4,
        editable = False,
    )

    consumer_name = models.CharField(max_length=100)
    event_id = models.UUIDField()
    processed_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "consumer_inbox"
        constraints = [
            models.UniqueConstraint(
                fields=["consumer_name", "event_id"],
                name = "unique_consumer_event",
            ),
        ]
    def __str__(self):
        return f"{self.consumer_name}:{self.event_id}"
