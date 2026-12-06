from typing import override

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

class Project(models.Model):
    name: models.CharField = models.CharField(max_length=50)
    owner: models.ForeignKey = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_names="projects"
    )

    @override
    def __str__(self):
        return str(self.name)

class User(AbstractUser):
    """A user of the group allocation application.

    AbstractUser already provides username, first_name, last_name, email,
    password and is_superuser (amongst others). We redefine first_name,
    last_name and email so that they are required, and so that no two users
    can share an email address.
    """

    first_name: CharField = CharField(max_length=50)
    last_name: CharField = CharField(max_length=50)
    email: EmailField = EmailField(unique=True)

    class Meta:
        ordering: list[str] = ["last_name", "first_name"]

    @override
    def __str__(self):
        return f"{self.get_full_name()} ({self.username})"
