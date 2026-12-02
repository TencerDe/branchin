from rest_framework import serializers

class RegistrationResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    is_verified = serializers.BooleanField()
    created_at = serializers.DateTimeField()