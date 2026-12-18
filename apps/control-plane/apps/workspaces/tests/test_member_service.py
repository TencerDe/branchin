from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from time import monotonic, sleep

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.test import TransactionTestCase

from apps.accounts.models import User
from apps.workspaces.services.member_service import change_member_role, remove_member
from apps.workspaces.services.workspace_service import create_workspace


class MemberServiceTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create(email="owner@example.com")
        self.workspace = create_workspace(user=self.owner, name="One")
        self.admin = User.objects.create(email="admin@example.com")
        self.admin_link = self.workspace.members.create(user=self.admin, role="admin")
        self.member = self.workspace.members.create(
            user=User.objects.create(email="member@example.com"),
        )

    def test_service_rejects_ownership_transfer(self):
        with self.assertRaises(ValidationError):
            change_member_role(
                user=self.owner,
                workspace_id=self.workspace.pk,
                member_id=self.member.pk,
                role="owner",
            )
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, "member")

    def test_waiting_removal_rechecks_admin_role_after_demotion(self):
        worker_pid = Queue()

        def remove_as_admin():
            try:
                connection.ensure_connection()
                worker_pid.put(connection.connection.info.backend_pid)
                remove_member(
                    user=self.admin,
                    workspace_id=self.workspace.pk,
                    member_id=self.member.pk,
                )
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=1) as executor:
            with transaction.atomic():
                change_member_role(
                    user=self.owner,
                    workspace_id=self.workspace.pk,
                    member_id=self.admin_link.pk,
                    role="member",
                )
                removal = executor.submit(remove_as_admin)

                # Wait for PostgreSQL to confirm contention before committing.
                pid = worker_pid.get(timeout=5)
                deadline = monotonic() + 5
                with connection.cursor() as cursor:
                    while monotonic() < deadline:
                        cursor.execute(
                            "SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))",
                            [pid],
                        )
                        if cursor.fetchone()[0]:
                            break
                        sleep(0.01)
                    else:
                        self.fail("Removal did not wait for the demotion")

            with self.assertRaises(PermissionDenied):
                removal.result(timeout=5)

        self.member.refresh_from_db()
        self.assertTrue(self.member.is_active)
