
from datetime import timedelta

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.accounts.models import User, PasswordResetToken
from apps.accounts.services.password_reset import (
    create_password_reset_token,
)
from apps.core.encryption import encrypt_email_delivery_data
from apps.core.models import EmailDelivery, OutboxEvent


PASSWORD_RESET_COOLDOWN_SECONDS = 60


@transaction.atomic
def request_password_reset(*, email):
    normalized_email = email.strip().lower()

    # Lock user first to prevent concurrent requests.
    user = (
        User.objects
        .select_for_update()
        .filter(email__iexact=normalized_email)
        .first()
    )

    # Do not reveal account existence.
    if user is None or not user.is_active:
        return False

    # Only verified accounts can request password resets.
    if not user.is_verified:
        return False

    now = timezone.now()
    cooldown_threshold = now - timedelta(
        seconds=PASSWORD_RESET_COOLDOWN_SECONDS
    )

    latest_delivery = (
        EmailDelivery.objects
        .filter(
            user=user,
            expires_at__gt=now,
        )
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )

    if (
        latest_delivery is not None
        and latest_delivery > cooldown_threshold
    ):
        return False

    # Revoke previously issued unused reset tokens.
    PasswordResetToken.objects.filter(
        user=user,
        used_at__isnull=True,
        revoked_at__isnull=True,
    ).update(revoked_at=now)

    # Generate replacement token.
    raw_token, reset_record = create_password_reset_token(user)

    encrypted_token = encrypt_email_delivery_data(raw_token)

    # Create encrypted email delivery.
    delivery = EmailDelivery.objects.create(
        user=user,
        encrypted_token=encrypted_token,
        expires_at=reset_record.expires_at,
    )

    # Calculate the next aggregate sequence.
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

    # Create durable event.
    OutboxEvent.objects.create(
        event_type="identity.password_reset.requested",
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
