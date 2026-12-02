from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from django.contrib.auth import get_user_model


from apps.accounts.serializers.registration import RegistrationSerializer
from apps.accounts.serializers.responses import RegistrationResponseSerializer
from apps.accounts.services.registration import register_user


User = get_user_model()

class EmailAlreadyRegistered(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "An account with this email already exists"
    default_code = "email_already_registered"


class RegistrationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = register_user(
                email = serializer.validated_data["email"],
                password = serializer.validated_data["password"],
                full_name = serializer.validated_data["full_name"],
            )
        except IntegrityError:
            #IT WILL HANDLE A DUPLICATE EMAIL CREATED CONCURRENTLY
            if User.objects.filter(
                email=serializer.validated_data["email"]
            ).exists():
                raise EmailAlreadyRegistered()

            raise

        response_data = RegistrationResponseSerializer(user).data

        return Response(
            response_data,
            status = status.HTTP_201_CREATED,
        )

#IMPORTANT DETAIL : THIS SERVICE ALREADY HAS ITS OWN ATOMIC TRANSACTION, SO WE WILL KEEP IT THAT WAY ONLY, PLEASE DO NOT ADD EMAIL DELIVERY OR REDIS PUBLICATION INSIDE THIS VIEW
#THE ENDPOINT FOR REGISTRATION IS http://127.0.0.1/8000/auth/register



