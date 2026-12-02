from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

User = get_user_model()

class RegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password= serializers.CharField(
        write_only = True,
        trim_whitespace = False,
        min_length = 8,
        max_length = 128
    )
    full_name = serializers.CharField(
        max_length = 150,
        trim_whitespace = True,
    )

    def validate_email(self, value):
        email = User.objects.normalize_email(value).lower()

        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError(
                "An account with this email already exists."
            )
        return email

    def validate_full_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Full name cannot be empty."
            )
        return value

    def validate_password(self, value):
        validate_password(value)
        return value