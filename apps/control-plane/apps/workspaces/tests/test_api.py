
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.workspaces.models import Workspace, WorkspaceMember


class WorkspaceAPITestCase(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="owner@example.com",
            password="StrongPassword@123",
        )

        self.member = User.objects.create_user(
            email="member@example.com",
            password="StrongPassword@123",
        )

        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="StrongPassword@123",
        )

        self.workspace = Workspace.objects.create(
            name="Branchin Development",
            slug="branchin-development",
            owner=self.user,
        )

        WorkspaceMember.objects.create(
            workspace=self.workspace,
            user=self.user,
            role=WorkspaceMember.Role.OWNER,
        )

        self.detail_url = reverse(
            "workspace-detail",
            kwargs={"workspace_id": self.workspace.id},
        )

        self.list_url = reverse("workspace-list-create")

        self.client.force_authenticate(user=self.user)

    # -------------------------
    # WORKSPACE CREATION
    # -------------------------

    def test_authenticated_user_can_create_workspace(self):
        response = self.client.post(
            self.list_url,
            {"name": "New Workspace"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            Workspace.objects.filter(
                name="New Workspace",
                owner=self.user,
            ).exists()
        )

    def test_workspace_creation_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.list_url,
            {"name": "New Workspace"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    # -------------------------
    # WORKSPACE LISTING
    # -------------------------

    def test_user_can_list_owned_workspaces(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            str(self.workspace.id),
        )

    def test_user_cannot_see_unrelated_workspaces(self):
        other_workspace = Workspace.objects.create(
            name="Other Workspace",
            slug="other-workspace",
            owner=self.other_user,
        )

        WorkspaceMember.objects.create(
            workspace=other_workspace,
            user=self.other_user,
            role=WorkspaceMember.Role.OWNER,
        )

        response = self.client.get(self.list_url)

        returned_ids = [
            item["id"] for item in response.data
        ]

        self.assertNotIn(
            str(other_workspace.id),
            returned_ids,
        )

    def test_inactive_membership_is_excluded_from_list(self):
        WorkspaceMember.objects.create(
            workspace=self.workspace,
            user=self.member,
            role=WorkspaceMember.Role.MEMBER,
            is_active=False,
        )

        self.client.force_authenticate(user=self.member)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_empty_workspace_list(self):
        WorkspaceMember.objects.filter(
            workspace=self.workspace,
            user=self.user,
        ).delete()

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    # -------------------------
    # WORKSPACE DETAIL
    # -------------------------

    def test_owner_can_retrieve_workspace(self):
        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["name"],
            "Branchin Development",
        )

    def test_active_member_can_retrieve_workspace(self):
        WorkspaceMember.objects.create(
            workspace=self.workspace,
            user=self.member,
            role=WorkspaceMember.Role.MEMBER,
        )

        self.client.force_authenticate(user=self.member)

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_unrelated_user_cannot_retrieve_workspace(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_inactive_member_cannot_retrieve_workspace(self):
        WorkspaceMember.objects.create(
            workspace=self.workspace,
            user=self.member,
            role=WorkspaceMember.Role.MEMBER,
            is_active=False,
        )

        self.client.force_authenticate(user=self.member)

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_nonexistent_workspace_returns_404(self):
        import uuid

        url = reverse(
            "workspace-detail",
            kwargs={"workspace_id": uuid.uuid4()},
        )

        response = self.client.get(url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_deleted_workspace_returns_404(self):
        self.workspace.status = Workspace.Status.DELETED
        self.workspace.save(update_fields=["status"])

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_detail_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
