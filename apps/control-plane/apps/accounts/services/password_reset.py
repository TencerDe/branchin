
import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import PasswordResetToken, User
from apps.accounts.models import AuthSession, RefreshToken

PASSWORD_RESET_TOKEN_EXPIRY_MINUTES = 15


def create_password_reset_token(user):
    raw_token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    expires_at = timezone.now() + timedelta(
        minutes=PASSWORD_RESET_TOKEN_EXPIRY_MINUTES
    )

    reset_token = PasswordResetToken.objects.create(
        user=user,
        token_hash=token_hash,
        expires_at=expires_at,
    )

    return raw_token, reset_token


class InvalidPasswordResetToken(Exception):
    pass


@transaction.atomic
def reset_user_password(*, raw_token, new_password):
    now = timezone.now()

    sessions = list(
        AuthSession.objects.select_for_update()
        .filter(
            user=user,
            revoked_at__isnull=True,
        )
        .order_by("id")
    )

    session_ids = [session.id for session in sessions]

    if session_ids:
        AuthSession.objects.filter(
            id__in=session_ids
        ).update(
            revoked_at=now,
            revoke_reason="password_reset",
        )

        RefreshToken.objects.filter(
            session_id__in=session_ids,
            revoked_at__isnull=True,
        ).update(
            revoked_at=now,
        )

    if not raw_token or not isinstance(raw_token, str):
        raise InvalidPasswordResetToken(
            "Invalid or expired password reset token."
        )

    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    try:
        token_reference = (
            PasswordResetToken.objects
            .only("id", "user_id")
            .get(token_hash=token_hash)
        )
    except PasswordResetToken.DoesNotExist:
        raise InvalidPasswordResetToken(
            "Invalid or expired password reset token."
        )

    try:
        user = User.objects.select_for_update().get(
            id=token_reference.user_id
        )
    except User.DoesNotExist:
        raise InvalidPasswordResetToken(
            "Invalid or expired password reset token."
        )

    try:
        reset_token = (
            PasswordResetToken.objects
            .select_for_update()
            .get(
                id=token_reference.id,
                token_hash=token_hash,
                user_id=user.id,
            )
        )
    except PasswordResetToken.DoesNotExist:
        raise InvalidPasswordResetToken(
            "Invalid or expired password reset token."
        )

    now = timezone.now()

    if (
        reset_token.used_at is not None
        or reset_token.revoked_at is not None
        or reset_token.expires_at <= now
    ):
        raise InvalidPasswordResetToken(
            "Invalid or expired password reset token."
        )

    try:
        validate_password(new_password, user=user)
    except ValidationError as exc:
        raise ValidationError(exc.messages)

    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])

    reset_token.used_at = now
    reset_token.save(update_fields=["used_at"])

    # Invalidate all other outstanding reset tokens.
    PasswordResetToken.objects.filter(
        user=user,
        used_at__isnull=True,
        revoked_at__isnull=True,
    ).exclude(
        id=reset_token.id
    ).update(
        revoked_at=now
    )

    return user
