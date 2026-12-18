from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.workspaces.models import Workspace, WorkspaceMember
from apps.workspaces.policies.workspace_policy import WorkspacePolicy


class WorkspaceMemberAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create(email="owner@example.com", full_name="Owner")
        cls.workspace = Workspace.objects.create(owner=cls.owner, name="One", slug="one")
        cls.owner_link = cls.workspace.members.create(user=cls.owner, role="owner")
        cls.admin = cls.add_member("admin", role="admin")
        cls.member = cls.add_member("member")
        cls.other = Workspace.objects.create(owner=cls.owner, name="Two", slug="two")
        cls.foreign = cls.other.members.create(user=cls.member.user)
        cls.url = reverse("workspace-member-list", args=[cls.workspace.pk])

    @classmethod
    def add_member(cls, name, **kwargs):
        user = User.objects.create(email=f"{name}@example.com", full_name=name)
        return cls.workspace.members.create(user=user, **kwargs)

    def setUp(self):
        self.client.force_authenticate(self.owner)

    def detail(self, member):
        return reverse("workspace-member-detail", args=[self.workspace.pk, member.pk])

    def change_role(self, member, role):
        return self.client.patch(self.detail(member), {"role": role}, format="json")

    def test_directory_only_returns_active_members_and_public_fields(self):
        self.add_member("removed", is_active=False)
        disabled = self.add_member("disabled")
        User.objects.filter(pk=disabled.user_id).update(is_active=False)
        self.client.force_authenticate(self.member.user)
        with self.assertNumQueries(3):
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertCountEqual([row["id"] for row in response.data], [
            str(self.owner_link.pk), str(self.admin.pk), str(self.member.pk),
        ])
        self.assertEqual(set(response.data[0]), {"id", "full_name", "role", "created_at"})

    def test_anonymous_requests_require_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.change_role(self.member, "admin").status_code, 401)
        self.assertEqual(self.client.delete(self.detail(self.member)).status_code, 401)

    def test_outsider_cannot_discover_workspace(self):
        self.client.force_authenticate(User.objects.create(email="outside@example.com"))
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.change_role(self.member, "admin").status_code, 404)
        self.assertEqual(self.client.delete(self.detail(self.member)).status_code, 404)

    def test_foreign_membership_is_never_a_valid_target(self):
        self.assertFalse(WorkspacePolicy.can_remove_member(
            user=self.owner, workspace=self.workspace, target_membership=self.foreign,
        ))
        self.assertEqual(self.change_role(self.foreign, "admin").status_code, 404)
        self.assertEqual(self.client.delete(self.detail(self.foreign)).status_code, 404)
        self.foreign.refresh_from_db()
        self.assertTrue(self.foreign.is_active)
        self.assertEqual(self.foreign.role, "member")

    def test_owner_can_promote_and_demote(self):
        for role in ("admin", "member"):
            response = self.change_role(self.member, role)
            self.assertEqual(response.status_code, 200)
            self.member.refresh_from_db()
            self.assertEqual(self.member.role, role)

    def test_cannot_transfer_ownership_or_assign_unknown_roles(self):
        for role in ("owner", "maintainer"):
            self.assertEqual(self.change_role(self.member, role).status_code, 400)
        self.assertEqual(self.change_role(self.owner_link, "member").status_code, 403)
        self.assertEqual(self.client.delete(self.detail(self.owner_link)).status_code, 403)

    def test_admin_cannot_remove_peers_or_change_roles(self):
        peer = self.add_member("peer", role="admin")
        self.client.force_authenticate(self.admin.user)
        self.assertEqual(self.change_role(self.member, "admin").status_code, 403)
        self.assertEqual(self.client.delete(self.detail(peer)).status_code, 403)
        self.assertEqual(self.client.delete(self.detail(self.owner_link)).status_code, 403)

    def test_regular_member_cannot_manage_members(self):
        self.client.force_authenticate(self.member.user)
        self.assertEqual(self.change_role(self.member, "admin").status_code, 403)
        self.assertEqual(self.client.delete(self.detail(self.add_member("peer"))).status_code, 403)

    def test_admin_removal_revokes_access_without_deleting_membership(self):
        self.client.force_authenticate(self.admin.user)
        self.assertEqual(self.client.delete(self.detail(self.member)).status_code, 204)
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_active)
        self.assertEqual(self.client.delete(self.detail(self.member)).status_code, 404)
        self.client.force_authenticate(self.member.user)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get(reverse("workspace-detail", args=[self.workspace.pk])).status_code, 404)
        self.assertTrue(WorkspaceMember.objects.get(pk=self.foreign.pk).is_active)

    def test_owner_can_remove_admin(self):
        self.assertEqual(self.client.delete(self.detail(self.admin)).status_code, 204)

    def test_deleting_workspace_blocks_reads_and_writes(self):
        self.workspace.status = Workspace.Status.DELETING
        self.workspace.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.change_role(self.member, "admin").status_code, 404)
        self.assertEqual(self.client.delete(self.detail(self.member)).status_code, 404)

    def test_revoked_membership_cannot_be_promoted(self):
        self.assertEqual(self.client.delete(self.detail(self.member)).status_code, 204)
        self.assertEqual(self.change_role(self.member, "admin").status_code, 404)
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_active)
        self.assertEqual(self.member.role, "member")

    def test_owner_id_is_protected_even_with_an_incorrect_role(self):
        self.owner_link.role = "member"
        self.owner_link.save()
        self.client.force_authenticate(self.admin.user)
        self.assertEqual(self.client.delete(self.detail(self.owner_link)).status_code, 403)

    def test_owner_role_alone_cannot_grant_owner_privileges(self):
        impostor = self.add_member("impostor", role="owner")
        self.assertEqual(self.change_role(impostor, "member").status_code, 403)
        self.assertEqual(self.client.delete(self.detail(impostor)).status_code, 403)

        self.client.force_authenticate(impostor.user)
        self.assertEqual(self.change_role(self.member, "admin").status_code, 403)
        self.assertEqual(self.client.delete(self.detail(self.member)).status_code, 403)

    def test_unchanged_role_returns_member_without_updating_timestamp(self):
        response = self.change_role(self.member, "member")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["full_name"], self.member.user.full_name)
        original = self.member.updated_at
        self.member.refresh_from_db()
        self.assertEqual(self.member.updated_at, original)
