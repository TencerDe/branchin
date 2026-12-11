import hashlib
import secrets
from datetime import timedelta

from django.core import signing
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import AuthSession, RefreshToken
from django.core.signing import BadSignature, SignatureExpired
from django.utils import timezone

from apps.accounts.models import AuthSession, RefreshToken


ACCESS_TOKEN_LIFETIME = timedelta(minutes=10)
SESSION_LIFETIME = timedelta(days=30)

ACCESS_TOKEN_SALT = "branchin.auth.access"


class AuthSessionNotAllowed(Exception):
    """Raised when an account is not allowed to create a session."""


def generate_access_token(*, user, session):
    """
    Generate a signed, short-lived access token.
    """

    payload = {
        "user_id": str(user.pk),
        "session_id": str(session.pk),
    }

    return signing.dumps(
        payload,
        salt=ACCESS_TOKEN_SALT,
    )


def generate_refresh_token():
    """
    Generate an opaque refresh token and its SHA-256 hash.
    """

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    return raw_token, token_hash


@transaction.atomic
def create_auth_session(*, user, user_agent=None, ip_address=None):
    """
    Create an authentication session and its initial refresh token.

    Returns:
        {
            "session": AuthSession,
            "access_token": str,
            "refresh_token": str,
        }
    """

    if not user.is_active or not user.is_verified:
        raise AuthSessionNotAllowed(
            "This account is not eligible for authentication."
        )

    now = timezone.now()
    session_expiry = now + SESSION_LIFETIME

    session = AuthSession.objects.create(
        user=user,
        expires_at=session_expiry,
        user_agent=user_agent,
        ip_address=ip_address,
    )

    raw_refresh_token, refresh_token_hash = generate_refresh_token()

    RefreshToken.objects.create(
        session=session,
        token_hash=refresh_token_hash,
        expires_at=session_expiry,
    )

    access_token = generate_access_token(
        user=user,
        session=session,
    )

    return {
        "session": session,
        "access_token": access_token,
        "refresh_token": raw_refresh_token,
    }


class InvalidAccessToken(Exception):
    """Raised when an access token is invalid or expired."""


def validate_access_token(*, raw_token):
    """
    Validate an access token and its associated authentication session.

    Returns:
        (user, session)

    Raises:
        InvalidAccessToken
    """

    if not raw_token:
        raise InvalidAccessToken("Invalid access token.")

    try:
        payload = signing.loads(
            raw_token,
            salt=ACCESS_TOKEN_SALT,
            max_age=int(ACCESS_TOKEN_LIFETIME.total_seconds()),
        )
    except (BadSignature, SignatureExpired):
        raise InvalidAccessToken("Invalid or expired access token.")

    if not isinstance(payload, dict):
        raise InvalidAccessToken("Invalid access token.")

    user_id = payload.get("user_id")
    session_id = payload.get("session_id")

    if not user_id or not session_id:
        raise InvalidAccessToken("Invalid access token.")

    try:
        session = (
            AuthSession.objects
            .select_related("user")
            .get(
                pk=session_id,
                user_id=user_id,
                revoked_at__isnull=True,
                expires_at__gt=timezone.now(),
            )
        )
    except (AuthSession.DoesNotExist, ValueError):
        raise InvalidAccessToken("Invalid or inactive session.")

    if not session.user.is_active or not session.user.is_verified:
        raise InvalidAccessToken("Account is not eligible.")

    return session.user, session


class InvalidRefreshToken(Exception):
    """Raised when a refresh token is invalid or expired."""


class RefreshTokenReplayDetected(Exception):
    """Raised when a previously consumed refresh token is reused."""


def refresh_auth_session(*, raw_refresh_token):
    """
    Rotate a refresh token and issue a new access token.

    A consumed refresh token triggers revocation of its entire session.
    """

    if not raw_refresh_token:
        raise InvalidRefreshToken("Invalid refresh token.")

    token_hash = hashlib.sha256(
        raw_refresh_token.encode("utf-8")
    ).hexdigest()

    # First lookup identifies the session without acquiring a token lock.
    token_reference = (
        RefreshToken.objects
        .filter(token_hash=token_hash)
        .values("session_id")
        .first()
    )

    if not token_reference:
        raise InvalidRefreshToken("Invalid refresh token.")

    replay_detected = False
    result = None

    with transaction.atomic():
        # Always lock the session before locking its refresh token.
        try:
            session = (
                AuthSession.objects
                .select_for_update()
                .select_related("user")
                .get(pk=token_reference["session_id"])
            )
        except AuthSession.DoesNotExist:
            raise InvalidRefreshToken("Invalid refresh token.")

        try:
            old_token = (
                RefreshToken.objects
                .select_for_update()
                .get(
                    token_hash=token_hash,
                    session=session,
                )
            )
        except RefreshToken.DoesNotExist:
            raise InvalidRefreshToken("Invalid refresh token.")

        now = timezone.now()

        # A consumed token is evidence of possible token theft.
        if old_token.used_at is not None:
            session.revoked_at = now
            session.revoke_reason = "refresh_reuse"
            session.save(
                update_fields=["revoked_at", "revoke_reason"]
            )

            RefreshToken.objects.filter(
                session=session,
                revoked_at__isnull=True,
            ).update(revoked_at=now)

            replay_detected = True

        else:
            if (
                session.revoked_at is not None
                or session.expires_at <= now
                or old_token.revoked_at is not None
                or old_token.expires_at <= now
            ):
                raise InvalidRefreshToken(
                    "Refresh token or session is inactive."
                )

            if (
                not session.user.is_active
                or not session.user.is_verified
            ):
                raise InvalidRefreshToken(
                    "Account is not eligible."
                )

            # Consume the existing refresh token.
            old_token.used_at = now
            old_token.save(update_fields=["used_at"])

            # Generate a replacement token.
            new_raw_token = secrets.token_urlsafe(32)
            new_token_hash = hashlib.sha256(
                new_raw_token.encode("utf-8")
            ).hexdigest()

            new_token = RefreshToken.objects.create(
                session=session,
                token_hash=new_token_hash,
                expires_at=session.expires_at,
            )

            # Preserve the replacement relationship.
            old_token.replaced_by = new_token
            old_token.save(update_fields=["replaced_by"])

            session.last_used_at = now
            session.save(update_fields=["last_used_at"])

            new_access_token = generate_access_token(
                user=session.user,
                session=session,
            )

            result = {
                "access_token": new_access_token,
                "refresh_token": new_raw_token,
                "session": session,
            }

    # Raise outside the transaction so revocation is committed.
    if replay_detected:
        raise RefreshTokenReplayDetected(
            "Refresh token reuse detected. Session revoked."
        )

    return result

