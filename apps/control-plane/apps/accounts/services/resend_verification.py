from datetime import timedelta

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.accounts.models import User, EmailVerificationToken
from apps.accounts.services.email_verification import (
    create_email_verification_token,
)
from apps.core.encryption import encrypt_email_delivery_data
from apps.core.models import EmailDelivery, OutboxEvent


RESEND_COOLDOWN_SECONDS = 60


@transaction.atomic
def resend_verification_email(*, email):
    normalized_email = email.strip().lower()
    user = (
        User.objects
        .select_for_update()
        .filter(email__iexact=normalized_email)
        .first()
    )

    if user is None or user.is_verified:
        return False

    now = timezone.now()
    cooldown_threshold = now - timedelta(
        seconds=RESEND_COOLDOWN_SECONDS
    )

    latest_delivery = (
        EmailDelivery.objects
        .filter(user=user)
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )

    if (
        latest_delivery is not None
        and latest_delivery > cooldown_threshold
    ):
        return False

    EmailVerificationToken.objects.filter(
        user=user,
        used_at__isnull = True,
        revoked_at__isnull = True,
    ).update(revoked_at=now)

    raw_token, verification_record = (
        create_email_verification_token(user)
    )

    encrypted_token = encrypt_email_delivery_data(raw_token)

    # Store encrypted token for asynchronous email delivery.
    delivery = EmailDelivery.objects.create(
        user=user,
        encrypted_token=encrypted_token,
        expires_at=verification_record.expires_at,
    )

    # Maintain increasing sequence numbers for this aggregate.
    previous_sequence = (
        OutboxEvent.objects
        .filter(
            aggregate_type="user",
            aggregate_id=user.id,
        )
        .aggregate(max_sequence=Max("sequence"))
        ["max_sequence"]
    )

    next_sequence = (previous_sequence or 0) + 1

    OutboxEvent.objects.create(
        event_type="identity.email_verification.requested",
        schema_version=1,
        aggregate_type="user",
        aggregate_id=user.id,
        sequence=next_sequence,
        payload={
            "email_delivery_id": str(delivery.id),
        },
        occurred_at=now,
    )

    return True

