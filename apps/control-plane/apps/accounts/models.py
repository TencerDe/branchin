from django.db import models
import uuid
from django.db.models.functions import Lower
from django.contrib.auth.models import AbstractBaseUser, PermissionManager, PermissionsMixin
from .managers import UserManager

# Create your models here.

class User(AbstractBaseUser, PermissionsMixin):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    email = models.EmailField(
        max_length=254,
        unique= True
    ) 

    full_name = models.CharField(
        max_length=150
    )

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default = False)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "users"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                Lower('email'),
                name = "unique_user_email_ci"
            )
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()

        super().save(*args, **kwargs)

    def __str__(self):
        return self.email

