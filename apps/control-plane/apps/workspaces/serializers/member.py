from rest_framework import serializers

from apps.workspaces.models import WorkspaceMember


class MemberResponseSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name")

    class Meta:
        model = WorkspaceMember
        fields = ("id", "full_name", "role", "created_at")
        read_only_fields = fields


class MemberRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(
        choices=(WorkspaceMember.Role.ADMIN, WorkspaceMember.Role.MEMBER),
    )
