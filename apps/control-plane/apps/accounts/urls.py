from django.urls import path
from apps.accounts.views.registration import RegistrationView
from apps.accounts.views.verification import EmailVerificationView
from apps.accounts.views.resend_verification import ResendVerificationView
from apps.accounts.views.forgot_password import ForgotPasswordView
from apps.accounts.views.reset_password import ResetPasswordView
from apps.accounts.views.login import LoginView
from apps.accounts.views.refresh import (CsrfCookieView,RefreshTokenView,)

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
    path(
        "resend-verification",
        ResendVerificationView.as_view(),
        name="resend-verification",
    ),

    path(
        "forgot-password",
        ForgotPasswordView.as_view(),
        name="forgot-password",
    ),
    path(
    "reset-password",
    ResetPasswordView.as_view(),
    name="reset-password",
    ),
    path("login", 
         LoginView.as_view(),
        name="login",
    ),
    path("csrf", 
         CsrfCookieView.as_view(), 
         name="csrf"
    ),
    path("refresh", 
         RefreshTokenView.as_view(),
         name="refresh"
    ),
]
