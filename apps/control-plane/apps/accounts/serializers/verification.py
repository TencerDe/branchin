from rest_framework import serializers


class EmailVerificationSerializer(serializers.Serializer):
    token = serializers.CharField(
        required = True,
        write_only = True,
        allow_blank = False,
        trim_whitespace = False,
        max_length = 512,
    )
    def validate_token(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Verification token cannot be emapty."
            )

        return value
