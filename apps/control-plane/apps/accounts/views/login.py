
from django.conf import settings
from django.contrib.auth import authenticate
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers.login import LoginSerializer
from apps.accounts.services.session_service import (
    ACCESS_TOKEN_LIFETIME,
    AuthSessionNotAllowed,
    create_auth_session,
)


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]

        user = authenticate(
            request,
            email=email,
            password=password,
        )

        # Generic response prevents account enumeration.
        if user is None or not user.is_verified:
            return Response(
                {"detail": "Invalid email or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            session_data = create_auth_session(
                user=user,
                user_agent=request.META.get("HTTP_USER_AGENT"),
                ip_address=request.META.get("REMOTE_ADDR"),
            )
        except AuthSessionNotAllowed:
            return Response(
                {"detail": "Invalid email or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        response = Response(
            {
                "access_token": session_data["access_token"],
                "token_type": "Bearer",
                "expires_in": int(
                    ACCESS_TOKEN_LIFETIME.total_seconds()
                ),
                "user": {
                    "id": str(user.pk),
                    "email": user.email,
                    "full_name": user.full_name,
                    "is_verified": user.is_verified,
                },
            },
            status=status.HTTP_200_OK,
        )

        refresh_cookie_secure = getattr(
            settings,
            "REFRESH_COOKIE_SECURE",
            not settings.DEBUG,
        )

        refresh_cookie_samesite = getattr(
            settings,
            "REFRESH_COOKIE_SAMESITE",
            "Lax",
        )

        response.set_cookie(
            key="branchin_refresh",
            value=session_data["refresh_token"],
            max_age=30 * 24 * 60 * 60,
            httponly=True,
            secure=refresh_cookie_secure,
            samesite=refresh_cookie_samesite,
            path="/auth/",
        )

        return response
