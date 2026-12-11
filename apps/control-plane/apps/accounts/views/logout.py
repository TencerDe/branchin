
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        session = request.auth_session
        now = timezone.now()

        session.revoked_at = now
        session.revoke_reason = "logout"
        session.save(
            update_fields=[
                "revoked_at",
                "revoke_reason",
            ]
        )

        session.refresh_tokens.filter(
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
