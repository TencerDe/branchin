
import hashlib
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APITestCase, APIClient

from apps.accounts.models import EmailVerificationToken, AuthSession, RefreshToken
from apps.core.encryption import decrypt_email_delivery_data
from apps.core.models import EmailDelivery, OutboxEvent
from apps.accounts.services.session_service import (
    ACCESS_TOKEN_LIFETIME,
    AuthSessionNotAllowed,
    InvalidAccessToken,
    InvalidRefreshToken,
    RefreshTokenReplayDetected,
    create_auth_session,
    generate_access_token,
    refresh_auth_session,
    validate_access_token,
)



User = get_user_model()


class UserModelTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="developer@example.com",
            password="StrongPassword123!",
            full_name="Test Developer",
        )

    def test_user_creation(self):
        self.assertEqual(self.user.email, "developer@example.com")

    def test_user_has_uuid_primary_key(self):
        self.assertIsInstance(self.user.id, uuid.UUID)

    def test_password_is_hashed(self):
        self.assertNotEqual(self.user.password, "StrongPassword123!")
        self.assertTrue(
            self.user.check_password("StrongPassword123!")
        )

    def test_email_is_normalized(self):
        self.assertEqual(self.user.email, self.user.email.lower())

    def test_user_is_not_staff_by_default(self):
        self.assertFalse(self.user.is_staff)

    def test_user_is_not_superuser_by_default(self):
        self.assertFalse(self.user.is_superuser)

    def test_user_is_not_verified_by_default(self):
        self.assertFalse(self.user.is_verified)

    def test_email_is_case_insensitive_unique(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(
                    email="DEVELOPER@EXAMPLE.COM",
                    password="AnotherStrongPassword123!",
                    full_name="Another Developer",
                )

    def test_superuser_creation(self):
        admin_user = User.objects.create_superuser(
            email="admin@example.com",
            password="AdminStrongPassword123!",
            full_name="Branchin Admin",
        )

        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)
        self.assertTrue(admin_user.is_active)
        self.assertTrue(admin_user.is_verified)


class RegistrationAPITests(APITestCase):

    endpoint = "/auth/register"

    def setUp(self):
        self.payload = {
            "email": "developer@example.com",
            "password": "A-Strong-Password-123!",
            "full_name": "Test Developer",
        }

    def test_successful_registration(self):
        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertIn("id", response.data)
        self.assertEqual(response.data["email"], self.payload["email"])
        self.assertFalse(response.data["is_verified"])
        self.assertNotIn("password", response.data)

        user = User.objects.get(email=self.payload["email"])

        self.assertEqual(
            EmailVerificationToken.objects.filter(user=user).count(),
            1,
        )
        self.assertEqual(
            EmailDelivery.objects.filter(user=user).count(),
            1,
        )
        self.assertEqual(
            OutboxEvent.objects.filter(
                aggregate_type="user",
                aggregate_id=user.id,
            ).count(),
            1,
        )

    def test_verification_token_is_hashed_and_encrypted(self):
        self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        user = User.objects.get(email=self.payload["email"])

        verification_record = EmailVerificationToken.objects.get(
            user=user
        )
        delivery = EmailDelivery.objects.get(user=user)

        raw_token = decrypt_email_delivery_data(
            delivery.encrypted_token
        )

        calculated_hash = hashlib.sha256(
            raw_token.encode("utf-8")
        ).hexdigest()

        self.assertEqual(
            calculated_hash,
            verification_record.token_hash,
        )
        self.assertIsNone(verification_record.used_at)
        self.assertIsNone(verification_record.revoked_at)
        self.assertTrue(delivery.encrypted_token)

    def test_duplicate_email_is_rejected(self):
        self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            User.objects.filter(email=self.payload["email"]).count(),
            1,
        )

    def test_invalid_email_is_rejected(self):
        self.payload["email"] = "invalid-email"

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_weak_password_is_rejected(self):
        self.payload["password"] = "password"

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_missing_full_name_is_rejected(self):
        self.payload.pop("full_name")

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    @patch(
        "apps.accounts.services.registration.encrypt_email_delivery_data",
        side_effect=RuntimeError("Simulated encryption failure"),
    )
    def test_registration_rolls_back_on_encryption_failure(
        self,
        mocked_encryption,
    ):
        with self.assertRaises(RuntimeError):
            self.client.post(
                self.endpoint,
                self.payload,
                format="json",
            )

        self.assertFalse(
            User.objects.filter(email=self.payload["email"]).exists()
        )
        self.assertEqual(EmailVerificationToken.objects.count(), 0)
        self.assertEqual(EmailDelivery.objects.count(), 0)
        self.assertEqual(OutboxEvent.objects.count(), 0)


class EmailResendAPITests(APITestCase):

    endpoint = "/auth/resend-verification"

    def setUp(self):
        self.user = User.objects.create_user(
            email="resend@example.com",
            password="StrongPassword123!",
            full_name="Resend Test User",
        )

        self.payload = {
            "email": self.user.email,
        }

        # Simulate an existing registration delivery.
        self.old_token = EmailVerificationToken.objects.create(
            user=self.user,
            token_hash=hashlib.sha256(
                b"old-verification-token"
            ).hexdigest(),
            expires_at=timezone.now() + timedelta(minutes=30),
        )

        self.old_delivery = EmailDelivery.objects.create(
            user=self.user,
            encrypted_token=b"old-encrypted-token",
            expires_at=self.old_token.expires_at,
        )

        # Move the original delivery outside the cooldown.
        EmailDelivery.objects.filter(
            pk=self.old_delivery.pk
        ).update(
            created_at=timezone.now() - timedelta(seconds=120)
        )

    def test_successful_resend(self):
        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_202_ACCEPTED,
        )

        self.assertEqual(
            EmailDelivery.objects.filter(user=self.user).count(),
            2,
        )
        self.assertEqual(
            OutboxEvent.objects.filter(
                aggregate_type="user",
                aggregate_id=self.user.id,
            ).count(),
            1,
        )

        self.old_token.refresh_from_db()
        self.assertIsNotNone(self.old_token.revoked_at)

    def test_resend_creates_new_valid_token(self):
        self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        new_token = (
            EmailVerificationToken.objects
            .filter(user=self.user)
            .exclude(id=self.old_token.id)
            .get()
        )

        self.assertNotEqual(
            new_token.token_hash,
            self.old_token.token_hash,
        )
        self.assertIsNone(new_token.used_at)
        self.assertIsNone(new_token.revoked_at)
        self.assertGreater(new_token.expires_at, timezone.now())

    def test_unknown_email_returns_generic_response(self):
        self.payload["email"] = "unknown@example.com"

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_202_ACCEPTED,
        )
        self.assertEqual(
            response.data["detail"],
            "If an eligible account exists, a verification email will be sent.",
        )
        self.assertEqual(EmailDelivery.objects.count(), 1)
        self.assertEqual(OutboxEvent.objects.count(), 0)

    def test_verified_account_returns_generic_response(self):
        self.user.is_verified = True
        self.user.save(update_fields=["is_verified"])

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_202_ACCEPTED,
        )
        self.assertEqual(EmailDelivery.objects.count(), 1)
        self.assertEqual(OutboxEvent.objects.count(), 0)

    def test_cooldown_prevents_another_resend(self):
        self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        delivery_count = EmailDelivery.objects.filter(
            user=self.user
        ).count()

        event_count = OutboxEvent.objects.filter(
            aggregate_id=self.user.id
        ).count()

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_202_ACCEPTED,
        )
        self.assertEqual(
            EmailDelivery.objects.filter(user=self.user).count(),
            delivery_count,
        )
        self.assertEqual(
            OutboxEvent.objects.filter(
                aggregate_id=self.user.id
            ).count(),
            event_count,
        )

    def test_old_revoked_token_cannot_verify_account(self):
        self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        from apps.accounts.services.email_verification import (
            InvalidVerificationToken,
            verify_email_token,
        )

        with self.assertRaises(InvalidVerificationToken):
            verify_email_token("old-verification-token")

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_verified)

    def test_new_token_can_verify_account(self):
        self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        new_delivery = (
            EmailDelivery.objects
            .filter(user=self.user)
            .exclude(id=self.old_delivery.id)
            .get()
        )

        raw_token = decrypt_email_delivery_data(
            new_delivery.encrypted_token
        )

        from apps.accounts.services.email_verification import (
            verify_email_token,
        )

        verified_user = verify_email_token(raw_token)

        self.assertTrue(verified_user.is_verified)

    def test_resend_rolls_back_on_encryption_failure(self):
        original_token_count = EmailVerificationToken.objects.filter(
            user=self.user
        ).count()

        original_delivery_count = EmailDelivery.objects.filter(
            user=self.user
        ).count()

        original_event_count = OutboxEvent.objects.filter(
            aggregate_id=self.user.id
        ).count()

        with patch(
            "apps.accounts.services.resend_verification.encrypt_email_delivery_data",
            side_effect=RuntimeError("Simulated encryption failure"),
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    self.endpoint,
                    self.payload,
                    format="json",
                )

        self.old_token.refresh_from_db()

        self.assertIsNone(self.old_token.revoked_at)

        self.assertEqual(
            EmailVerificationToken.objects.filter(
                user=self.user
            ).count(),
            original_token_count,
        )
        self.assertEqual(
            EmailDelivery.objects.filter(
                user=self.user
            ).count(),
            original_delivery_count,
        )
        self.assertEqual(
            OutboxEvent.objects.filter(
                aggregate_id=self.user.id
            ).count(),
            original_event_count,
        )



class SessionServiceTests(TestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="session@example.com",
            password="StrongPassword@123",
            full_name="Session Test User",
            is_verified=True,
        )

    def create_session(self):
        return create_auth_session(user=self.user)

    def test_session_creation(self):
        result = self.create_session()

        self.assertIsNotNone(result["session"])
        self.assertTrue(result["access_token"])
        self.assertTrue(result["refresh_token"])

        self.assertEqual(
            AuthSession.objects.filter(user=self.user).count(),
            1,
        )

        self.assertEqual(
            RefreshToken.objects.filter(
                session=result["session"]
            ).count(),
            1,
        )

    def test_refresh_token_is_stored_as_hash(self):
        result = self.create_session()

        expected_hash = hashlib.sha256(
            result["refresh_token"].encode("utf-8")
        ).hexdigest()

        stored_token = RefreshToken.objects.get(
            session=result["session"]
        )

        self.assertEqual(stored_token.token_hash, expected_hash)
        self.assertNotEqual(
            stored_token.token_hash,
            result["refresh_token"],
        )

    def test_unverified_user_cannot_create_session(self):
        self.user.is_verified = False
        self.user.save(update_fields=["is_verified"])

        with self.assertRaises(AuthSessionNotAllowed):
            self.create_session()

    def test_inactive_user_cannot_create_session(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        with self.assertRaises(AuthSessionNotAllowed):
            self.create_session()

    def test_valid_access_token(self):
        result = self.create_session()

        user, session = validate_access_token(
            raw_token=result["access_token"]
        )

        self.assertEqual(user, self.user)
        self.assertEqual(session, result["session"])

    def test_invalid_access_token(self):
        with self.assertRaises(InvalidAccessToken):
            validate_access_token(
                raw_token="invalid-token"
            )

    def test_expired_access_token(self):
        result = self.create_session()

        with patch(
            "apps.accounts.services.session_service.ACCESS_TOKEN_LIFETIME",
            timedelta(seconds=-1),
        ):
            with self.assertRaises(InvalidAccessToken):
                validate_access_token(
                    raw_token=result["access_token"]
                )

    def test_revoked_session_rejects_access_token(self):
        result = self.create_session()

        session = result["session"]
        session.revoked_at = timezone.now()
        session.revoke_reason = "logout"
        session.save(
            update_fields=["revoked_at", "revoke_reason"]
        )

        with self.assertRaises(InvalidAccessToken):
            validate_access_token(
                raw_token=result["access_token"]
            )

    def test_expired_session_rejects_access_token(self):
        result = self.create_session()

        session = result["session"]
        session.expires_at = timezone.now() - timedelta(seconds=1)
        session.save(update_fields=["expires_at"])

        with self.assertRaises(InvalidAccessToken):
            validate_access_token(
                raw_token=result["access_token"]
            )

    def test_valid_refresh_rotates_token(self):
        initial = self.create_session()

        old_raw_token = initial["refresh_token"]

        result = refresh_auth_session(
            raw_refresh_token=old_raw_token
        )

        self.assertTrue(result["access_token"])
        self.assertTrue(result["refresh_token"])

        old_hash = hashlib.sha256(
            old_raw_token.encode("utf-8")
        ).hexdigest()

        old_token = RefreshToken.objects.get(
            token_hash=old_hash
        )

        new_hash = hashlib.sha256(
            result["refresh_token"].encode("utf-8")
        ).hexdigest()

        new_token = RefreshToken.objects.get(
            token_hash=new_hash
        )

        self.assertIsNotNone(old_token.used_at)
        self.assertEqual(old_token.replaced_by, new_token)
        self.assertIsNone(new_token.used_at)

    def test_new_refresh_token_can_be_used(self):
        initial = self.create_session()

        first_rotation = refresh_auth_session(
            raw_refresh_token=initial["refresh_token"]
        )

        second_rotation = refresh_auth_session(
            raw_refresh_token=first_rotation["refresh_token"]
        )

        self.assertTrue(second_rotation["access_token"])
        self.assertTrue(second_rotation["refresh_token"])

    def test_reusing_old_refresh_token_revokes_session(self):
        initial = self.create_session()

        refresh_auth_session(
            raw_refresh_token=initial["refresh_token"]
        )

        with self.assertRaises(RefreshTokenReplayDetected):
            refresh_auth_session(
                raw_refresh_token=initial["refresh_token"]
            )

        session = AuthSession.objects.get(
            pk=initial["session"].pk
        )

        self.assertIsNotNone(session.revoked_at)
        self.assertEqual(
            session.revoke_reason,
            "refresh_reuse",
        )

    def test_replay_revokes_remaining_refresh_tokens(self):
        initial = self.create_session()

        first_rotation = refresh_auth_session(
            raw_refresh_token=initial["refresh_token"]
        )

        with self.assertRaises(RefreshTokenReplayDetected):
            refresh_auth_session(
                raw_refresh_token=initial["refresh_token"]
            )

        new_hash = hashlib.sha256(
            first_rotation["refresh_token"].encode("utf-8")
        ).hexdigest()

        new_token = RefreshToken.objects.get(
            token_hash=new_hash
        )

        self.assertIsNotNone(new_token.revoked_at)

    def test_unknown_refresh_token(self):
        with self.assertRaises(InvalidRefreshToken):
            refresh_auth_session(
                raw_refresh_token="unknown-refresh-token"
            )

    def test_expired_refresh_token(self):
        initial = self.create_session()

        token_hash = hashlib.sha256(
            initial["refresh_token"].encode("utf-8")
        ).hexdigest()

        token = RefreshToken.objects.get(
            token_hash=token_hash
        )

        token.expires_at = timezone.now() - timedelta(seconds=1)
        token.save(update_fields=["expires_at"])

        with self.assertRaises(InvalidRefreshToken):
            refresh_auth_session(
                raw_refresh_token=initial["refresh_token"]
            )

    def test_revoked_refresh_token(self):
        initial = self.create_session()

        token_hash = hashlib.sha256(
            initial["refresh_token"].encode("utf-8")
        ).hexdigest()

        token = RefreshToken.objects.get(
            token_hash=token_hash
        )

        token.revoked_at = timezone.now()
        token.save(update_fields=["revoked_at"])

        with self.assertRaises(InvalidRefreshToken):
            refresh_auth_session(
                raw_refresh_token=initial["refresh_token"]
            )

    def test_revoked_session_rejects_refresh(self):
        initial = self.create_session()

        session = initial["session"]
        session.revoked_at = timezone.now()
        session.revoke_reason = "logout"
        session.save(
            update_fields=["revoked_at", "revoke_reason"]
        )

        with self.assertRaises(InvalidRefreshToken):
            refresh_auth_session(
                raw_refresh_token=initial["refresh_token"]
            )

    def test_inactive_user_cannot_refresh(self):
        initial = self.create_session()

        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        with self.assertRaises(InvalidRefreshToken):
            refresh_auth_session(
                raw_refresh_token=initial["refresh_token"]
            )

    def test_unverified_user_cannot_refresh(self):
        initial = self.create_session()

        self.user.is_verified = False
        self.user.save(update_fields=["is_verified"])

        with self.assertRaises(InvalidRefreshToken):
            refresh_auth_session(
                raw_refresh_token=initial["refresh_token"]
            )


class LoginAPITests(APITestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="login@example.com",
            password="StrongPassword@123",
            full_name="Login Test User",
            is_verified=True,
        )

        self.url = "/auth/login"

    def test_successful_login(self):
        response = self.client.post(
            self.url,
            {
                "email": "login@example.com",
                "password": "StrongPassword@123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access_token", response.data)
        self.assertEqual(response.data["token_type"], "Bearer")
        self.assertIn("user", response.data)

        self.assertIn("branchin_refresh", response.cookies)

        cookie = response.cookies["branchin_refresh"]
        self.assertTrue(cookie["httponly"])

    def test_invalid_password(self):
        response = self.client.post(
            self.url,
            {
                "email": "login@example.com",
                "password": "WrongPassword@123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_unknown_email(self):
        response = self.client.post(
            self.url,
            {
                "email": "unknown@example.com",
                "password": "StrongPassword@123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_unverified_user_cannot_login(self):
        self.user.is_verified = False
        self.user.save(update_fields=["is_verified"])

        response = self.client.post(
            self.url,
            {
                "email": "login@example.com",
                "password": "StrongPassword@123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_inactive_user_cannot_login(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.client.post(
            self.url,
            {
                "email": "login@example.com",
                "password": "StrongPassword@123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_missing_password(self):
        response = self.client.post(
            self.url,
            {"email": "login@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_login_creates_session(self):
        self.client.post(
            self.url,
            {
                "email": "login@example.com",
                "password": "StrongPassword@123",
            },
            format="json",
        )

        self.assertEqual(
            AuthSession.objects.filter(user=self.user).count(),
            1,
        )

        self.assertEqual(
            RefreshToken.objects.filter(
                session__user=self.user
            ).count(),
            1,
        )

    def test_refresh_token_not_returned_in_json(self):
        response = self.client.post(
            self.url,
            {
                "email": "login@example.com",
                "password": "StrongPassword@123",
            },
            format="json",
        )

        self.assertNotIn("refresh_token", response.data)


class RefreshTokenAPITests(APITestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email="refresh@example.com",
            password="StrongPassword@123",
            full_name="Refresh Test User",
            is_verified=True,
        )

        self.session_data = create_auth_session(
            user=self.user
        )

        self.client.cookies["branchin_refresh"] = (
            self.session_data["refresh_token"]
        )

    def test_successful_refresh(self):
        response = self.client.post(
            "/auth/refresh",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access_token", response.data)
        self.assertIn("branchin_refresh", response.cookies)
        self.assertNotIn("refresh_token", response.data)

    def test_missing_refresh_cookie(self):
        self.client.cookies.pop("branchin_refresh", None)

        response = self.client.post(
            "/auth/refresh",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_refresh_rotates_old_token(self):
        old_token = self.session_data["refresh_token"]

        response = self.client.post(
            "/auth/refresh",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        old_hash = hashlib.sha256(
            old_token.encode("utf-8")
        ).hexdigest()

        old_record = RefreshToken.objects.get(
            token_hash=old_hash
        )

        self.assertIsNotNone(old_record.used_at)

    def test_reused_token_returns_401(self):
        self.client.post(
            "/auth/refresh",
            {},
            format="json",
        )

        # Simulate replay using the original cookie.
        self.client.cookies["branchin_refresh"] = (
            self.session_data["refresh_token"]
        )

        response = self.client.post(
            "/auth/refresh",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

        self.session_data["session"].refresh_from_db()

        self.assertIsNotNone(
            self.session_data["session"].revoked_at
        )

    def test_invalid_refresh_token(self):
        self.client.cookies["branchin_refresh"] = (
            "invalid-token"
        )

        response = self.client.post(
            "/auth/refresh",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_refresh_token_not_returned_in_json(self):
        response = self.client.post(
            "/auth/refresh",
            {},
            format="json",
        )

        self.assertNotIn("refresh_token", response.data)


class LogoutAllAPITests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="logoutall@example.com",
            password="TestPassword123!",
            is_verified=True,
        )

        session_data_1 = create_auth_session(user=self.user)
        session_data_2 = create_auth_session(user=self.user)

        self.session1 = session_data_1["session"]
        self.access1 = session_data_1["access_token"]
        self.refresh1 = session_data_1["refresh_token"]

        self.session2 = session_data_2["session"]
        self.access2 = session_data_2["access_token"]
        self.refresh2 = session_data_2["refresh_token"]

        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {self.access1}"
        )
        self.client.cookies["branchin_refresh"] = self.refresh1

    def test_logout_all_revokes_every_session(self):
        response = self.client.post("/auth/logout-all")

        self.assertEqual(response.status_code, 204)

        self.session1.refresh_from_db()
        self.session2.refresh_from_db()

        self.assertIsNotNone(self.session1.revoked_at)
        self.assertIsNotNone(self.session2.revoked_at)

        self.assertEqual(
            self.session1.revoke_reason,
            "logout_all",
        )
        self.assertEqual(
            self.session2.revoke_reason,
            "logout_all",
        )

    def test_logout_all_revokes_all_refresh_tokens(self):
        self.client.post("/auth/logout-all")

        self.assertFalse(
            self.session1.refresh_tokens.filter(
                revoked_at__isnull=True
            ).exists()
        )

        self.assertFalse(
            self.session2.refresh_tokens.filter(
                revoked_at__isnull=True
            ).exists()
        )

    def test_logout_all_does_not_affect_other_users(self):
        other_user = User.objects.create_user(
            email="another@example.com",
            password="TestPassword123!",
            is_verified=True,
        )

        other_session_data = create_auth_session(
            user=other_user
        )
        other_session = other_session_data["session"]

        self.client.post("/auth/logout-all")

        other_session.refresh_from_db()

        self.assertIsNone(other_session.revoked_at)

    def test_logout_all_requires_authentication(self):
        client = APIClient()

        response = client.post("/auth/logout-all")

        self.assertEqual(response.status_code, 401)


class CurrentUserAPITests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="me@example.com",
            password="TestPassword123!",
            is_verified=True,
        )

        session_data = create_auth_session(user=self.user)

        self.session = session_data["session"]
        self.access_token = session_data["access_token"]

        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {self.access_token}"
        )

    def test_authenticated_user_can_get_profile(self):
        response = self.client.get("/auth/me")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["email"],
            self.user.email,
        )
        self.assertEqual(
            response.data["full_name"],
            self.user.full_name,
        )

    def test_unauthenticated_user_cannot_get_profile(self):
        client = APIClient()

        response = client.get("/auth/me")

        self.assertEqual(response.status_code, 401)


        