from rest_framework import serializers


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(
        required=True,
        max_length=254,
    )

    def validate_email(self, value):
        return value.strip().lower()
