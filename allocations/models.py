from typing import override

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from allocations.services.attainment_policy import AttainmentPolicy
from allocations.services.ethnicity_policy import EthnicityDiversityPolicy
from allocations.services.gender_policy import GenderRepresentationPolicy
from allocations.services.policies import AllocationPolicy
from allocations.services.team_size_policy import TeamSizePolicy


class Project(models.Model):
    name: models.CharField = models.CharField(max_length=50)
    owner: models.ForeignKey = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_names="projects"
    )

    @override
    def __str__(self):
        return str(self.name)


class ProjectPolicyConfig(models.Model):
    project: models.OneToOneField = models.OneToOneField(
        Project, on_delete=models.CASCADE, related_names="policy_config"
    )

    # Team size policy fields
    team_size_priority: models.PositiveSmallIntegerField = (
        models.PositiveSmallIntegerField(
            default=100, validators=[MaxValueValidator(100)]
        )
    )
    min_team_size: models.PositiveSmallIntegerField = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1)]
    )
    max_team_size: models.PositiveSmallIntegerField = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1)]
    )
    team_size_hard_condition: models.BooleanField = models.BooleanField(default=True)

    # Gender representation policy fields
    gender_hard_condition: models.BooleanField = models.BooleanField(default=False)
    gender_priority: models.PositiveSmallIntegerField = (
        models.PositiveSmallIntegerField(
            default=80, validators=[MaxValueValidator(100)]
        )
    )

    # Prior attainment policy fields
    prior_attainment_max_spread: models.PositiveSmallIntegerField = (
        models.PositiveSmallIntegerField(
            default=15, validators=[MaxValueValidator(100)]
        )
    )
    prior_attainment_hard_condition: models.BooleanField = models.BooleanField(
        default=False
    )
    prior_attainment_priority: models.PositiveSmallIntegerField = (
        models.PositiveSmallIntegerField(
            default=50, validators=[MaxValueValidator(100)]
        )
    )

    # Ethnicity diversity policy fields
    ethnicity_diversity_hard_condition: models.BooleanField = models.BooleanField(
        default=False
    )
    ethnicity_diversity_priority: models.PositiveSmallIntegerField = (
        models.PositiveSmallIntegerField(
            default=80, validators=[MaxValueValidator(100)]
        )
    )
    ethnicity_diversity_min_categories: models.PositiveSmallIntegerField = (
        models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(2)])
    )

    # Additional attribute policy fields
    # TODO

    def to_allocation_policies(self) -> list[AllocationPolicy]:
        policies: list[AllocationPolicy] = []
        if self.team_size_priority > 0:
            policies.append(
                TeamSizePolicy(
                    min_size=self.min_team_size,
                    max_size=self.max_team_size,
                    priority=self.team_size_priority,
                    hard_condition=self.team_size_hard_condition,
                )
            )
        if self.gender_priority > 0:
            policies.append(
                GenderRepresentationPolicy(
                    priority=self.gender_priority,
                    hard_condition=self.gender_hard_condition,
                )
            )
        if self.prior_attainment_priority > 0:
            policies.append(
                AttainmentPolicy(
                    priority=self.prior_attainment_priority,
                    max_spread=self.prior_attainment_max_spread,
                    hard_condition=self.prior_attainment_hard_condition,
                )
            )
        if self.ethnicity_diversity_priority > 0:
            policies.append(
                EthnicityDiversityPolicy(
                    priority=self.ethnicity_diversity_priority,
                    min_categories=self.ethnicity_diversity_min_categories,
                    hard_condition=self.ethnicity_diversity_hard_condition,
                )
            )
        return policies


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
