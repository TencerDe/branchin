import hashlib
import secrets
from datetime import timedelta
from django.utils import timezone
from apps.accounts.models import EmailVerificationToken
from django.db import transaction


def create_email_verification_token(user):
    #Generatinga  cryptographically secure random token
    raw_token = secrets.token_urlsafe(32)
    #store only SHA-256 hash in the database
    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    expires_at = timezone.now() + timedelta(minutes=30)
    verification_token = EmailVerificationToken.objects.create(
        user = user,
        token_hash = token_hash,
        expires_at = expires_at,
    )

    return raw_token , verification_token


class InvalidVerificationToken(Exception):
    pass

def verify_email_token(raw_token):
    if not raw_token or not isinstance(raw_token, str):
        raise InvalidVerificationToken(
            "Invalid or expired verification token."
        )

    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    with transaction.atomic():
        try:
            verification_token = (
                EmailVerificationToken.objects
                .select_for_update()
                .select_related("user")
                .get(token_hash=token_hash)
            )
        except EmailVerificationToken.DoesNotExist:
            raise InvalidVerificationToken(
                "Invalid or expired verification token."
            )

        now = timezone.now()

        if verification_token.used_at is not None:
            raise InvalidVerificationToken(
                "Invalid or expired verification token."
            )

        if verification_token.expires_at <= now:
            raise InvalidVerificationToken(
                "Invalid or expired verification token."
            )

        user = verification_token.user

        if not user.is_verified:
            user.is_verified = True
            user.save(update_fields=["is_verified", "updated_at"])

        verification_token.used_at = now
        verification_token.save(update_fields=["used_at"])

    return user


