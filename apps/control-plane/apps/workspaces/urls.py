from django.urls import path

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
]
