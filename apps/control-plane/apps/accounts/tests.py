import hashlib 
from unittest.mock import patch
from rest_framework import status
from rest_framework.test import APITestCase
from apps.accounts.models import EmailVerificationToken
from apps.core.encryption import decrypt_email_delivery_data
from apps.core.models import EmailDelivery, OutboxEvent
import uuid
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase


User = get_user_model()


class UserModelTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="developer@example.com",
            password="StrongPassword123!",
            full_name="Test Developer",
        )

    def test_user_creation(self):
        self.assertEqual(
            self.user.email,
            "developer@example.com",
        )

    def test_user_has_uuid_primary_key(self):
        self.assertIsInstance(self.user.id, uuid.UUID)

    def test_password_is_hashed(self):
        self.assertNotEqual(
            self.user.password,
            "StrongPassword123!",
        )
        self.assertTrue(
            self.user.check_password("StrongPassword123!")
        )

    def test_email_is_normalized(self):
        self.assertEqual(
            self.user.email,
            self.user.email.lower(),
        )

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
            "email":"developer@example.com",
            "password":"A-Strong-Password-123!",
            "full_name":"Test Developer",
        }

    def test_successful_registration(self):
        response = self.client.post(
            self.endpoint,
            self.payload,
            format = "json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("id", response.data)
        self.assertEqual(response.data["email"], self.payload["email"])
        self.assertFalse(response.data["is_verified"])
        self.assertNotIn("password", response.data)

        user = User.objects.get(email = self.payload["email"])

        self.assertEqual(
            EmailVerificationToken.objects.filter(user=user).count(),1
        )
        self.assertEqual(
            EmailDelivery.objects.filter(user=user).count(),1
        )
        self.assertEqual(
            OutboxEvent.objects.filter(
                aggregate_type = "user",
                aggregate_id = user.id,
            ).count(),
            1,
        )

        def test_verification_token_is_hashed_and_encrypted(self):
            self.client.post(
                self.endpoint,
                self.payload,
                format = "json",
            )

            user = User.objects.get(email = self.payload["email"])

            verification_record = EmailVerificationToken.objects.get(user=user)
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

        # Current serializer checks duplicates before reaching the view.
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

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

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_weak_password_is_rejected(self):
        self.payload["password"] = "password"

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_missing_full_name_is_rejected(self):
        self.payload.pop("full_name")

        response = self.client.post(
            self.endpoint,
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch(
        "apps.accounts.services.registration.encrypt_email_delivery_data",
        side_effect=RuntimeError("Simulated encryption failure"),
    )
    def test_registration_rolls_back_on_encryption_failure(self, mocked_encryption):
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

