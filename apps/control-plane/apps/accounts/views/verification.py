from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.accounts.serializers.verification import EmailVerificationSerializer
from apps.accounts.services.email_verification import InvalidVerificationToken, verify_email_token


class EmailVerificationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = EmailVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        raw_token = serializer.validated_data["token"]

        try:
            user = verify_email_token(raw_token)

        except InvalidVerificationToken:
            return Response(
                {
                    "detail": "Invalid or expired verification token."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "detail": "Email verified successfully.",
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "is_verified": user.is_verified,
                },
            },
            status=status.HTTP_200_OK,
        )

