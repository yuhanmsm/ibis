from datetime import datetime
from typing import TYPE_CHECKING, Protocol, override

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from allocations.services.additional_attributes_policy import AdditionalAttributesPolicy
from allocations.services.attainment_policy import AttainmentPolicy
from allocations.services.ethnicity_policy import EthnicityDiversityPolicy
from allocations.services.gender_policy import GenderRepresentationPolicy
from allocations.services.policies import AllocationPolicy
from allocations.services.team_size_policy import TeamSizePolicy

if TYPE_CHECKING:
    from collections.abc import Iterable

    class _StudentRelatedManager(Protocol):
        def all(self) -> Iterable[Student]: ...
        def count(self) -> int: ...


class Project(models.Model):
    name: str = models.CharField(max_length=50)
    owner: models.ForeignKey = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="projects"
    )
    # Set once when the project is created, so the menu can show and sort by it
    created_at: datetime = models.DateTimeField(auto_now_add=True)

    if TYPE_CHECKING:
        id: int = ...

    @override
    def __str__(self):
        return str(self.name)


class ProjectPolicyConfig(models.Model):
    project: models.OneToOneField = models.OneToOneField(
        Project, on_delete=models.CASCADE, related_name="policy_config"
    )

    # Team size policy fields
    team_size_priority: int = models.PositiveSmallIntegerField(
        default=100, validators=[MaxValueValidator(100)]
    )
    min_team_size: int = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1)]
    )
    max_team_size: int = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1)]
    )
    team_size_hard_condition: bool = models.BooleanField(default=True)

    # Gender representation policy fields
    gender_priority: int = models.PositiveSmallIntegerField(
        default=80, validators=[MaxValueValidator(100)]
    )
    gender_hard_condition: bool = models.BooleanField(default=False)

    # Prior attainment policy fields
    prior_attainment_priority: int = models.PositiveSmallIntegerField(
        default=50, validators=[MaxValueValidator(100)]
    )
    prior_attainment_max_spread: int = models.PositiveSmallIntegerField(
        default=15, validators=[MaxValueValidator(100)]
    )
    prior_attainment_hard_condition: bool = models.BooleanField(default=False)

    # Ethnicity diversity policy fields
    ethnicity_diversity_priority: int = models.PositiveSmallIntegerField(
        default=80, validators=[MaxValueValidator(100)]
    )
    ethnicity_diversity_min_categories: int = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(2)]
    )
    ethnicity_diversity_hard_condition: int = models.BooleanField(default=False)

    # Additional attribute policy fields
    ambition_priority: int = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(100)]
    )
    ambition_hard_condition: bool = models.BooleanField(default=False)
    schedule_priority: int = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(100)]
    )
    schedule_hard_condition: bool = models.BooleanField(default=False)

    def to_allocation_policies(self) -> list[AllocationPolicy]:
        policies: list[AllocationPolicy] = []
        if self.team_size_priority > 0 or self.team_size_hard_condition:
            policies.append(
                TeamSizePolicy(
                    min_size=self.min_team_size,
                    max_size=self.max_team_size,
                    priority=self.team_size_priority,
                    hard_condition=self.team_size_hard_condition,
                )
            )
        if self.gender_priority > 0 or self.gender_hard_condition:
            policies.append(
                GenderRepresentationPolicy(
                    priority=self.gender_priority,
                    hard_condition=self.gender_hard_condition,
                )
            )
        if self.prior_attainment_priority > 0 or self.prior_attainment_hard_condition:
            policies.append(
                AttainmentPolicy(
                    priority=self.prior_attainment_priority,
                    max_spread=self.prior_attainment_max_spread,
                    hard_condition=self.prior_attainment_hard_condition,
                )
            )
        if (
            self.ethnicity_diversity_priority > 0
            or self.ethnicity_diversity_hard_condition
        ):
            policies.append(
                EthnicityDiversityPolicy(
                    priority=self.ethnicity_diversity_priority,
                    min_categories=self.ethnicity_diversity_min_categories,
                    hard_condition=self.ethnicity_diversity_hard_condition,
                )
            )
        if self.ambition_priority > 0 or self.ambition_hard_condition:
            policies.append(
                AdditionalAttributesPolicy(
                    attribute="ambition",
                    priority=self.ambition_priority,
                    hard_condition=self.ambition_hard_condition,
                )
            )
        if self.schedule_priority > 0 or self.schedule_hard_condition:
            policies.append(
                AdditionalAttributesPolicy(
                    attribute="schedule",
                    priority=self.schedule_priority,
                    hard_condition=self.schedule_hard_condition,
                )
            )
        return policies


class Team(models.Model):
    project: Project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="teams"
    )
    name: str = models.CharField(max_length=100)

    if TYPE_CHECKING:
        id: int = ...
        members: _StudentRelatedManager = ...


class Student(models.Model):
    project: Project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="students"
    )
    team: Team | None = models.ForeignKey(
        Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="members"
    )
    first_name: str = models.CharField(max_length=100)
    last_name: str = models.CharField(max_length=100)
    email: str = models.EmailField()
    gender: int = models.PositiveSmallIntegerField(default=0)
    ethnicity: int = models.PositiveSmallIntegerField(default=0)
    c_score: int | None = models.PositiveSmallIntegerField(null=True, blank=True)
    ambition: int | None = models.IntegerField(null=True, blank=True)
    schedule: int | None = models.IntegerField(null=True, blank=True)

    if TYPE_CHECKING:
        id: int = ...

    class Meta:
        constraints: list[models.UniqueConstraint] = [
            models.UniqueConstraint(
                fields=["project", "email"], name="unique_student_email_per_project"
            )
        ]


class User(AbstractUser):
    """A user of the group allocation application.

    AbstractUser already provides username, first_name, last_name, email,
    password and is_superuser (amongst others). We redefine first_name,
    last_name and email so that they are required, and so that no two users
    can share an email address.
    """

    first_name: models.CharField = models.CharField(max_length=50)
    last_name: models.CharField = models.CharField(max_length=50)
    email: models.EmailField = models.EmailField(unique=True)

    class Meta:
        ordering: list[str] = ["last_name", "first_name"]

    @override
    def __str__(self):
        return f"{self.get_full_name()} ({self.username})"
