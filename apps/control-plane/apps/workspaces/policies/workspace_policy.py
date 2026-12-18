from apps.workspaces.models import Workspace, WorkspaceMember


class WorkspacePolicy:

    @staticmethod
    def get_active_membership(*, user, workspace):
        if not user or not user.is_authenticated or not user.is_active:
            return None

        if workspace.status != Workspace.Status.ACTIVE:
            return None

        return WorkspaceMember.objects.filter(
            workspace=workspace,
            user=user,
            is_active=True,
        ).first()

    @classmethod
    def can_view(cls, *, user, workspace):
        return cls.get_active_membership(
            user=user,
            workspace=workspace,
        ) is not None

    @classmethod
    def can_update(cls, *, user, workspace):
        membership = cls.get_active_membership(
            user=user,
            workspace=workspace,
        )

        if membership is None:
            return False

        return membership.role in (
            WorkspaceMember.Role.OWNER,
            WorkspaceMember.Role.ADMIN,
        )

    @classmethod
    def can_delete(cls, *, user, workspace):
        membership = cls.get_active_membership(
            user=user,
            workspace=workspace,
        )

        if membership is None:
            return False

        return (
            membership.role == WorkspaceMember.Role.OWNER
            and workspace.owner_id == user.id
        )

    @classmethod
    def can_view_members(cls, *, user, workspace):
        return cls.can_view(
            user=user,
            workspace=workspace,
        )

    @classmethod
    def can_manage_members(cls, *, user, workspace):
        return cls.can_update(
            user=user,
            workspace=workspace,
        )

    @staticmethod
    def _is_managed_member(workspace, target_membership):
        return (
            target_membership.workspace_id == workspace.pk
            and target_membership.is_active
            and target_membership.user_id != workspace.owner_id
            and target_membership.role in (
                WorkspaceMember.Role.ADMIN,
                WorkspaceMember.Role.MEMBER,
            )
        )

    @classmethod
    def can_change_member_roles(cls, *, user, workspace, target_membership=None):
        if target_membership is not None and not cls._is_managed_member(
            workspace, target_membership
        ):
            return False

        return cls.can_delete(user=user, workspace=workspace)

    @classmethod
    def can_remove_member(cls, *, user, workspace, target_membership):
        if not cls._is_managed_member(workspace, target_membership):
            return False

        membership = cls.get_active_membership(user=user, workspace=workspace)
        if membership is None:
            return False

        if membership.role == WorkspaceMember.Role.ADMIN:
            return target_membership.role == WorkspaceMember.Role.MEMBER

        return (
            membership.role == WorkspaceMember.Role.OWNER
            and workspace.owner_id == user.pk
        )
