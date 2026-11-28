from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import User

class AccountCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("email", "full_name")


class AccountChangeForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"

