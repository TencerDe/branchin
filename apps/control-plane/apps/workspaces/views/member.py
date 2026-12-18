from django.http import Http404
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.workspaces.models import Workspace, WorkspaceMember
from apps.workspaces.policies.workspace_policy import WorkspacePolicy
from apps.workspaces.serializers.member import (
    MemberResponseSerializer,
    MemberRoleSerializer,
)
from apps.workspaces.services.member_service import change_member_role, remove_member


class WorkspaceMemberListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, workspace_id):
        workspace = get_object_or_404(Workspace, pk=workspace_id)
        if not WorkspacePolicy.can_view_members(user=request.user, workspace=workspace):
            raise Http404

        members = (
            workspace.members.filter(is_active=True, user__is_active=True)
            .select_related("user")
            .only("id", "role", "created_at", "user__full_name", "workspace_id")
            .order_by("created_at", "id")
        )
        return Response(MemberResponseSerializer(members, many=True).data)


class WorkspaceMemberDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, workspace_id, member_id):
        serializer = MemberRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            member = change_member_role(
                user=request.user,
                workspace_id=workspace_id,
                member_id=member_id,
                role=serializer.validated_data["role"],
            )
        except (Workspace.DoesNotExist, WorkspaceMember.DoesNotExist):
            raise Http404

        return Response(MemberResponseSerializer(member).data)

    def delete(self, request, workspace_id, member_id):
        try:
            remove_member(
                user=request.user,
                workspace_id=workspace_id,
                member_id=member_id,
            )
        except (Workspace.DoesNotExist, WorkspaceMember.DoesNotExist):
            raise Http404

        return Response(status=status.HTTP_204_NO_CONTENT)
