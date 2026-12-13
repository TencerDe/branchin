import uuid
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.text import slugify
from apps.workspaces.models import Workspace, WorkspaceMember


def create_workspace(*, user, name):
    if not user.is_authenticated or not user.is_active:
        raise ValidationError("An active authenticated user is required.")
    if not isinstance(name, str):
        raise ValidationError("Workspace name must be string.")

    name = name.strip()

    if not name:
        raise ValidationError("Workspace name cannot be empty.")
    if len(name) > 100:
        raise ValidationError("Workspace name cannot exceed 100 characters.")

    base_slug = slugify(name) or "workspace"

    with transaction.atomic():
        for attempt in range(10):
            suffix = "" if attempt == 0 else f"-{uuid.uuid4().hex[:8]}"
            slug = f"{base_slug[:120 - len(suffix)]}{suffix}"

            try:
                with transaction.atomic():
                    created_workspace = Workspace.objects.create(
                        name = name,
                        slug = slug,
                        owner = user,
                    )
                    WorkspaceMember.objects.create(
                        workspace = created_workspace,
                        user = user,
                        role = WorkspaceMember.Role.OWNER,
                    )

                    return created_workspace

            except IntegrityError:
                if Workspace.objects.filter(slug=slug).exists():
                    continue
                raise
        raise ValidationError(
            "Unable to generate a unique workspace slug."
        )

