
from django.http import Http404
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.workspaces.serializers.workspace import (
    WorkspaceCreateSerializer,
    WorkspaceResponseSerializer,
)
from apps.workspaces.services.workspace_service import create_workspace
from apps.workspaces.policies.workspace_policy import WorkspacePolicy
from apps.workspaces.models import Workspace


class WorkspaceListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        workspaces = (
            Workspace.objects
            .filter(
                members__user=request.user,
                members__is_active=True,
                status=Workspace.Status.ACTIVE,
            )
            .distinct()
            .order_by("-created_at")
        )

        serializer = WorkspaceResponseSerializer(
            workspaces,
            many=True,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = WorkspaceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        workspace = create_workspace(
            user=request.user,
            name=serializer.validated_data["name"],
        )

        response_serializer = WorkspaceResponseSerializer(workspace)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class WorkspaceDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, workspace_id):
        workspace = get_object_or_404(
            Workspace,
            id=workspace_id,
        )

        if not WorkspacePolicy.can_view(
            user=request.user,
            workspace=workspace,
        ):
            raise Http404

        serializer = WorkspaceResponseSerializer(workspace)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


