
from rest_framework import serializers

from apps.workspaces.models import Workspace


class WorkspaceCreateSerializer(serializers.Serializer):
    name = serializers.CharField(
        max_length=100,
        trim_whitespace=True,
        allow_blank=False,
    )


class WorkspaceResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workspace
        fields = (
            "id",
            "name",
            "slug",
            "status",
            "created_at",
        )
        read_only_fields = fields
