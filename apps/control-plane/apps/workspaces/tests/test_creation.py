
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.db import IntegrityError

from apps.accounts.models import User
from apps.workspaces.models import Workspace, WorkspaceMember
from apps.workspaces.services.workspace_service import create_workspace


class WorkspaceCreationServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="workspace@example.com",
            password="TestPassword123!",
            is_verified=True,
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
            name="My Workspace",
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

    def test_different_users_can_create_same_workspace_name(self):
        another_user = User.objects.create_user(
            email="another@example.com",
            password="TestPassword123!",
            is_verified=True,
        )

        first = create_workspace(
            user=self.user,
            name="Development",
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
                name="     ",
            )

    def test_non_string_name_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_workspace(
                user=self.user,
                name=None,
            )

    def test_inactive_user_is_rejected(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            create_workspace(
                user=self.user,
                name="Inactive Workspace",
            )

        self.assertEqual(Workspace.objects.count(), 0)

    def test_membership_failure_rolls_back_workspace(self):
        with self.assertRaises(IntegrityError):
            with self.captureOnCommitCallbacks(execute=True):
                # Force membership creation to fail.
                from unittest.mock import patch

                with patch(
                    "apps.workspaces.services.workspace_service."
                    "WorkspaceMember.objects.create",
                    side_effect=IntegrityError("Simulated failure"),
                ):
                    create_workspace(
                        user=self.user,
                        name="Rollback Workspace",
                    )

        self.assertFalse(
            Workspace.objects.filter(
                name="Rollback Workspace"
            ).exists()
        )

