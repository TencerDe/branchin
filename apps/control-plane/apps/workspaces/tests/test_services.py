
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.contrib.auth.models import AnonymousUser

from apps.workspaces.models import Workspace, WorkspaceMember
from apps.workspaces.services.workspace_service import create_workspace


User = get_user_model()


class WorkspaceServiceTestCase(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="owner@example.com",
            password="StrongPassword@123",
        )

    def test_create_workspace_successfully(self):
        workspace = create_workspace(
            user=self.user,
            name="Branchin Development",
        )

        self.assertIsInstance(workspace, Workspace)
        self.assertEqual(workspace.name, "Branchin Development")
        self.assertEqual(workspace.slug, "branchin-development")
        self.assertEqual(workspace.owner, self.user)

    def test_creator_gets_owner_membership(self):
        workspace = create_workspace(
            user=self.user,
            name="Branchin",
        )

        membership = WorkspaceMember.objects.get(
            workspace=workspace,
            user=self.user,
        )

        self.assertEqual(
            membership.role,
            WorkspaceMember.Role.OWNER,
        )
        self.assertTrue(membership.is_active)

    def test_duplicate_names_generate_unique_slugs(self):
        first = create_workspace(
            user=self.user,
            name="Branchin",
        )

        second = create_workspace(
            user=self.user,
            name="Branchin",
        )

        self.assertNotEqual(first.slug, second.slug)
        self.assertEqual(first.name, second.name)

    def test_different_users_can_create_same_workspace_name(self):
        first = create_workspace(
            user=self.user,
            name="Development",
        )

        another_user = User.objects.create_user(
            email="another@example.com",
            password="StrongPassword@123",
        )

        second = create_workspace(
            user=another_user,
            name="Development",
        )

        self.assertNotEqual(first.slug, second.slug)

    def test_whitespace_name_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_workspace(
                user=self.user,
                name="   ",
            )

    def test_non_string_name_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_workspace(
                user=self.user,
                name=123,
            )

    def test_inactive_user_is_rejected(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            create_workspace(
                user=self.user,
                name="Branchin",
            )

    def test_anonymous_user_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_workspace(
                user=AnonymousUser(),
                name="Branchin",
            )

    def test_name_over_100_characters_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_workspace(
                user=self.user,
                name="A" * 101,
            )

    def test_membership_failure_rolls_back_workspace_creation(self):
        initial_count = Workspace.objects.count()

        with patch.object(
            WorkspaceMember.objects,
            "create",
            side_effect=IntegrityError("Simulated membership failure"),
        ):
            with self.assertRaises(IntegrityError):
                create_workspace(
                    user=self.user,
                    name="Rollback Test",
                )

        self.assertEqual(
            Workspace.objects.count(),
            initial_count,
        )

        self.assertFalse(
            Workspace.objects.filter(name="Rollback Test").exists()
        )
