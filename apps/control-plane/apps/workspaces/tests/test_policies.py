
from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.workspaces.models import Workspace, WorkspaceMember
from apps.workspaces.policies.workspace_policy import WorkspacePolicy


User = get_user_model()


class WorkspacePolicyTestCase(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            email="owner@example.com",
            password="StrongPassword@123",
        )

        self.admin = User.objects.create_user(
            email="admin@example.com",
            password="StrongPassword@123",
        )

        self.member = User.objects.create_user(
            email="member@example.com",
            password="StrongPassword@123",
        )

        self.unrelated_user = User.objects.create_user(
            email="unrelated@example.com",
            password="StrongPassword@123",
        )

        self.workspace = Workspace.objects.create(
            name="Branchin",
            slug="branchin",
            owner=self.owner,
        )

        self.owner_membership = WorkspaceMember.objects.create(
            workspace=self.workspace,
            user=self.owner,
            role=WorkspaceMember.Role.OWNER,
        )

        self.admin_membership = WorkspaceMember.objects.create(
            workspace=self.workspace,
            user=self.admin,
            role=WorkspaceMember.Role.ADMIN,
        )

        self.member_membership = WorkspaceMember.objects.create(
            workspace=self.workspace,
            user=self.member,
            role=WorkspaceMember.Role.MEMBER,
        )

    # --------------------------------------------------
    # Workspace visibility
    # --------------------------------------------------

    def test_owner_can_view_workspace(self):
        self.assertTrue(
            WorkspacePolicy.can_view(
                user=self.owner,
                workspace=self.workspace,
            )
        )

    def test_admin_can_view_workspace(self):
        self.assertTrue(
            WorkspacePolicy.can_view(
                user=self.admin,
                workspace=self.workspace,
            )
        )

    def test_member_can_view_workspace(self):
        self.assertTrue(
            WorkspacePolicy.can_view(
                user=self.member,
                workspace=self.workspace,
            )
        )

    def test_unrelated_user_cannot_view_workspace(self):
        self.assertFalse(
            WorkspacePolicy.can_view(
                user=self.unrelated_user,
                workspace=self.workspace,
            )
        )

    # --------------------------------------------------
    # Workspace updates
    # --------------------------------------------------

    def test_owner_can_update_workspace(self):
        self.assertTrue(
            WorkspacePolicy.can_update(
                user=self.owner,
                workspace=self.workspace,
            )
        )

    def test_admin_can_update_workspace(self):
        self.assertTrue(
            WorkspacePolicy.can_update(
                user=self.admin,
                workspace=self.workspace,
            )
        )

    def test_member_cannot_update_workspace(self):
        self.assertFalse(
            WorkspacePolicy.can_update(
                user=self.member,
                workspace=self.workspace,
            )
        )

    # --------------------------------------------------
    # Workspace deletion
    # --------------------------------------------------

    def test_owner_can_delete_workspace(self):
        self.assertTrue(
            WorkspacePolicy.can_delete(
                user=self.owner,
                workspace=self.workspace,
            )
        )

    def test_admin_cannot_delete_workspace(self):
        self.assertFalse(
            WorkspacePolicy.can_delete(
                user=self.admin,
                workspace=self.workspace,
            )
        )

    def test_member_cannot_delete_workspace(self):
        self.assertFalse(
            WorkspacePolicy.can_delete(
                user=self.member,
                workspace=self.workspace,
            )
        )

    # --------------------------------------------------
    # Member visibility and management
    # --------------------------------------------------

    def test_members_can_be_viewed_by_all_active_members(self):
        for user in (self.owner, self.admin, self.member):
            with self.subTest(user=user.email):
                self.assertTrue(
                    WorkspacePolicy.can_view_members(
                        user=user,
                        workspace=self.workspace,
                    )
                )

    def test_owner_can_manage_members(self):
        self.assertTrue(
            WorkspacePolicy.can_manage_members(
                user=self.owner,
                workspace=self.workspace,
            )
        )

    def test_admin_can_manage_members(self):
        self.assertTrue(
            WorkspacePolicy.can_manage_members(
                user=self.admin,
                workspace=self.workspace,
            )
        )

    def test_member_cannot_manage_members(self):
        self.assertFalse(
            WorkspacePolicy.can_manage_members(
                user=self.member,
                workspace=self.workspace,
            )
        )

    # --------------------------------------------------
    # Role management
    # --------------------------------------------------

    def test_only_owner_can_change_member_roles(self):
        self.assertTrue(
            WorkspacePolicy.can_change_member_roles(
                user=self.owner,
                workspace=self.workspace,
            )
        )

        self.assertFalse(
            WorkspacePolicy.can_change_member_roles(
                user=self.admin,
                workspace=self.workspace,
            )
        )

        self.assertFalse(
            WorkspacePolicy.can_change_member_roles(
                user=self.member,
                workspace=self.workspace,
            )
        )

    # --------------------------------------------------
    # Member removal
    # --------------------------------------------------

    def test_owner_can_remove_admin(self):
        self.assertTrue(
            WorkspacePolicy.can_remove_member(
                user=self.owner,
                workspace=self.workspace,
                target_membership=self.admin_membership,
            )
        )

    def test_admin_can_remove_regular_member(self):
        self.assertTrue(
            WorkspacePolicy.can_remove_member(
                user=self.admin,
                workspace=self.workspace,
                target_membership=self.member_membership,
            )
        )

    def test_admin_cannot_remove_owner(self):
        self.assertFalse(
            WorkspacePolicy.can_remove_member(
                user=self.admin,
                workspace=self.workspace,
                target_membership=self.owner_membership,
            )
        )

    def test_owner_cannot_remove_themselves(self):
        self.assertFalse(
            WorkspacePolicy.can_remove_member(
                user=self.owner,
                workspace=self.workspace,
                target_membership=self.owner_membership,
            )
        )

    def test_member_cannot_remove_another_member(self):
        self.assertFalse(
            WorkspacePolicy.can_remove_member(
                user=self.member,
                workspace=self.workspace,
                target_membership=self.admin_membership,
            )
        )

    # --------------------------------------------------
    # Inactive membership and account handling
    # --------------------------------------------------

    def test_inactive_membership_cannot_access_workspace(self):
        self.member_membership.is_active = False
        self.member_membership.save(update_fields=["is_active"])

        self.assertFalse(
            WorkspacePolicy.can_view(
                user=self.member,
                workspace=self.workspace,
            )
        )

    def test_inactive_user_cannot_access_workspace(self):
        self.member.is_active = False
        self.member.save(update_fields=["is_active"])

        self.assertFalse(
            WorkspacePolicy.can_view(
                user=self.member,
                workspace=self.workspace,
            )
        )

    def test_deleted_workspace_cannot_be_accessed(self):
        self.workspace.status = Workspace.Status.DELETED
        self.workspace.save(update_fields=["status"])

        self.assertFalse(
            WorkspacePolicy.can_view(
                user=self.owner,
                workspace=self.workspace,
            )
        )

    def test_deleting_workspace_cannot_be_accessed(self):
        self.workspace.status = Workspace.Status.DELETING
        self.workspace.save(update_fields=["status"])

        self.assertFalse(
            WorkspacePolicy.can_view(
                user=self.owner,
                workspace=self.workspace,
            )
        )

    def test_anonymous_user_cannot_access_workspace(self):
        from django.contrib.auth.models import AnonymousUser

        self.assertFalse(
            WorkspacePolicy.can_view(
                user=AnonymousUser(),
                workspace=self.workspace,
            )
        )
