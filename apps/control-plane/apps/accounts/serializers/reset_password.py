from rest_framework import serializers


class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.CharField(
        required=True,
        write_only=True,
        allow_blank=False,
        trim_whitespace=False,
        max_length=512,
    )

    new_password = serializers.CharField(
        required=True,
        write_only=True,
        allow_blank=False,
        trim_whitespace=False,
        max_length=128,
    )

    def validate_token(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Reset token cannot be empty."
            )
        return value

    def validate_new_password(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Password cannot be empty."
            )
        return value
