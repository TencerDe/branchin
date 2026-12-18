from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.workspaces.models import Workspace, WorkspaceMember
from apps.workspaces.policies.workspace_policy import WorkspacePolicy


def _locked_member(*, workspace_id, member_id):
    # Serialize changes before reading either membership, including the actor's role.
    workspace = Workspace.objects.select_for_update().get(
        pk=workspace_id,
        status=Workspace.Status.ACTIVE,
    )
    return (
        workspace.members.select_for_update(of=("self",))
        .select_related("user")
        .get(pk=member_id, is_active=True)
    )


def _deny_access(*, user, workspace):
    if not WorkspacePolicy.can_view_members(user=user, workspace=workspace):
        raise Workspace.DoesNotExist
    raise PermissionDenied


@transaction.atomic
def change_member_role(*, user, workspace_id, member_id, role):
    member = _locked_member(workspace_id=workspace_id, member_id=member_id)
    if not WorkspacePolicy.can_change_member_roles(
        user=user,
        workspace=member.workspace,
        target_membership=member,
    ):
        _deny_access(user=user, workspace=member.workspace)

    if role not in (WorkspaceMember.Role.ADMIN, WorkspaceMember.Role.MEMBER):
        raise ValidationError("Invalid workspace member role.")

    if member.role != role:
        member.role = role
        member.save(update_fields=["role", "updated_at"])
    return member


@transaction.atomic
def remove_member(*, user, workspace_id, member_id):
    member = _locked_member(workspace_id=workspace_id, member_id=member_id)
    if not WorkspacePolicy.can_remove_member(
        user=user,
        workspace=member.workspace,
        target_membership=member,
    ):
        _deny_access(user=user, workspace=member.workspace)

    member.is_active = False
    member.save(update_fields=["is_active", "updated_at"])
