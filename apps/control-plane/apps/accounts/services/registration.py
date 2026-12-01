from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User, EmailVerificationToken
from apps.accounts.services.email_verification import (
    create_email_verification_token,
)
from apps.core.encryption import encrypt_email_delivery_data
from apps.core.models import EmailDelivery, OutboxEvent


@transaction.atomic
def register_user(*, email, password, full_name):
    #CREATING THE ACCOUNT
    user = User.objects.create_user(
        email = email,
        password = password,
        full_name = full_name,
    )

    #GENERATING THE VERIFICATION TOKEN
    raw_token, verification_record = (
        create_email_verification_token(user)
    )

    #ENCRYPPTING THE VERIFICATION TOKEN
    encrypted_token = encrypt_email_delivery_data(raw_token)

    #CREATE THE SEPARATE DELIVERY RECORD
    delivery = EmailDelivery.objects.create(
        user = user,
        encrypted_token = encrypted_token,
        expires_at = verification_record.expires_at,
    )

    #CREATING THE DURABLE OUTBOX EVENT
    OutboxEvent.objects.create(
        event_type = "identity.email_verification.requested",
        schema_version = 1,
        aggregate_type = "user",
        aggregate_id = user.id,
        sequence = 1,
        payload = {
            "email_delivery_id": str(delivery.id),
        },
        occurred_at = timezone.now()
    )

    return user


