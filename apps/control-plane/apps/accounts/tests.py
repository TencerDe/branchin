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
