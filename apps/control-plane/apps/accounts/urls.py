from django.urls import path
from apps.accounts.views.registration import RegistrationView
from apps.accounts.views.verification import EmailVerificationView

urlpatterns = [
    path("register",
         RegistrationView.as_view(),
         name = "register",
         ),
    path(
        "verify-email",
        EmailVerificationView.as_view(),
        name="verify-email",
    ),
]
