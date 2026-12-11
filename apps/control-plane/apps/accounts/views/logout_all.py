from django.conf import settings
from django.db import transaction
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AuthSession, RefreshToken


class LogoutAllView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        now = timezone.now()

        sessions = list(
            AuthSession.objects.select_for_update()
            .filter(
                user=request.user,
                revoked_at__isnull=True,
            )
            .order_by("id")
        )

        session_ids = [session.id for session in sessions]

        if session_ids:
            AuthSession.objects.filter(
                id__in=session_ids,
            ).update(
                revoked_at=now,
                revoke_reason="logout_all",
            )

            RefreshToken.objects.filter(
                session_id__in=session_ids,
                revoked_at__isnull=True,
            ).update(
                revoked_at=now,
            )

        response = Response(
            status=status.HTTP_204_NO_CONTENT
        )

        response.delete_cookie(
            key="branchin_refresh",
            path="/auth/",
            samesite=getattr(
                settings,
                "REFRESH_COOKIE_SAMESITE",
                "Lax",
            ),
        )

        return response