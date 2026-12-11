
from rest_framework.authentication import (
    BaseAuthentication,
    get_authorization_header,
)
from rest_framework.exceptions import AuthenticationFailed

from apps.accounts.services.session_service import (
    InvalidAccessToken,
    validate_access_token,
)


class BranchinTokenAuthentication(BaseAuthentication):

    keyword = b"bearer"

    def authenticate(self, request):
        auth = get_authorization_header(request).split()

        if not auth:
            return None

        if auth[0].lower() != self.keyword:
            return None

        if len(auth) != 2:
            raise AuthenticationFailed(
                "Invalid authorization header."
            )

        try:
            raw_token = auth[1].decode("utf-8")
        except UnicodeDecodeError:
            raise AuthenticationFailed(
                "Invalid access token."
            )

        try:
            user, session = validate_access_token(
                raw_token=raw_token
            )
        except InvalidAccessToken:
            raise AuthenticationFailed(
                "Invalid or expired access token."
            )

        request.auth_session = session

        return user, session

    def authenticate_header(self, request):
        return "Bearer"
