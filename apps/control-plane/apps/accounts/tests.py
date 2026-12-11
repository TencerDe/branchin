
import hashlib
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import EmailVerificationToken
from apps.core.encryption import decrypt_email_delivery_data
from apps.core.models import EmailDelivery, OutboxEvent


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
