from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers.forgot_password import (
    ForgotPasswordSerializer,
)
from apps.accounts.services.forgot_password import (
    request_password_reset,
)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        request_password_reset(
            email=serializer.validated_data["email"]
        )

        return Response(
            {
                "detail": (
                    "If an eligible account exists, "
                    "password reset instructions will be sent."
                )
            },
            status=status.HTTP_202_ACCEPTED,
        )
