from datetime import timedelta
from django.conf import settings
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.accounts.services.session_service import (
    ACCESS_TOKEN_LIFETIME,
    InvalidRefreshToken,
    RefreshTokenReplayDetected,
    refresh_auth_session,
)


def set_refresh_cookie(response, token, max_age):
    response.set_cookie(
        key = "branchin_refresh",
        value = token,
        max_age = max_age,
        httponly = True,
        secure = getattr(
            settings,
            "REFRESH_COOKIE_SECURE",
            not settings.DEBUG,
        ),
        samesite=getattr(
            settings, 
            "REFRESH_COOKIE_SAMESITE",
            "Lax",
        ),
        path = "/auth",
    )


class CsrfCookieView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({
            "csrfToken": get_token(request),
        })


@method_decorator(csrf_protect, name="dispatch")
class RefreshTokenView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        raw_refresh_token = request.COOKIES.get(
            "branchin_refresh"
        )

        if not raw_refresh_token:
            return Response(
                {"detail": "Refresh token is missing."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            result = refresh_auth_session(
                raw_refresh_token=raw_refresh_token,
            )

        except RefreshTokenReplayDetected:
            response = Response(
                {"detail": "Session revoked. Please log in again."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            response.delete_cookie(
                "branchin_refresh",
                path="/auth/",
                samesite=getattr(
                    settings,
                    "REFRESH_COOKIE_SAMESITE",
                    "Lax",
                ),
            )
            return response

        except InvalidRefreshToken:
            response = Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            response.delete_cookie(
                "branchin_refresh",
                path="/auth/",
                samesite=getattr(
                    settings,
                    "REFRESH_COOKIE_SAMESITE",
                    "Lax",
                ),
            )
            return response

        remaining_lifetime = int(
            (result["session"].expires_at - timezone.now()).total_seconds()
        )

        response = Response(
            {
                "access_token": result["access_token"],
                "token_type": "Bearer",
                "expires_in": int(
                    ACCESS_TOKEN_LIFETIME.total_seconds()
                ),
            },
            status=status.HTTP_200_OK,
        )

        set_refresh_cookie(
            response,
            result["refresh_token"],
            max_age=max(0, remaining_lifetime),
        )

        return response

