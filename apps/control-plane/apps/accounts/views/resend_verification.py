from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers.resend_verification import (
    ResendVerificationSerializer,
)
from apps.accounts.services.resend_verification import (
    resend_verification_email,
)


class ResendVerificationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = ResendVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        resend_verification_email(
            email=serializer.validated_data["email"]
        )

        return Response(
            {
                "detail": (
                    "If an eligible account exists, "
                    "a verification email will be sent."
                )
            },
            status=status.HTTP_202_ACCEPTED,
        )