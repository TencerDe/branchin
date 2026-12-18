from django.urls import path

from apps.workspaces.views.member import (
    WorkspaceMemberDetailAPIView,
    WorkspaceMemberListAPIView,
)
from apps.workspaces.views.workspace import WorkspaceListCreateAPIView, WorkspaceDetailAPIView


urlpatterns = [
    path("workspaces",
        WorkspaceListCreateAPIView.as_view(),
        name="workspace-list-create",
    ),
    path(
        "workspaces/<uuid:workspace_id>",
        WorkspaceDetailAPIView.as_view(),
        name="workspace-detail",
    ),
    path(
        "workspaces/<uuid:workspace_id>/members",
        WorkspaceMemberListAPIView.as_view(),
        name="workspace-member-list",
    ),
    path(
        "workspaces/<uuid:workspace_id>/members/<uuid:member_id>",
        WorkspaceMemberDetailAPIView.as_view(),
        name="workspace-member-detail",
    ),
]
