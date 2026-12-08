"""Tests of the views in allocations/views/policy_views.py."""

from typing import Any, override

from django.http import HttpResponse
from django.test import TestCase
from django.urls import reverse

from allocations.models import Project, ProjectPolicyConfig, User
from allocations.tests.helpers import (
    PASSWORD,
    create_superuser,
    create_user,
    log_in_url_for,
    messages_in,
)


class DefinePoliciesViewTestCase(TestCase):
    """Tests of the policy configuration view."""

    @override
    def setUp(self) -> None:
        self.user: User = create_user()  # johndoe
        self.project: Project = Project.objects.create(
            name="Ibis", owner=self.user
        )
        self.url: str = reverse("policies", kwargs={"project_id": self.project.id})
        self.valid_post_data: dict[str, Any] = {
            "min_team_size": 4,
            "max_team_size": 6,
            "team_size_priority": 100,
            "team_size_hard_condition": "on",
            "gender_priority": 90,
            "ethnicity_diversity_min_categories": 3,
            "ethnicity_diversity_priority": 75,
            "prior_attainment_max_spread": 20,
            "prior_attainment_priority": 60,
            "ambition_priority": 30,
            "schedule_priority": 0,
        }

    def test_define_policies_url(self) -> None:
        self.assertEqual(self.url, f"/dashboard/{self.project.id}/policies/")

    def test_get_redirects_when_not_logged_in(self) -> None:
        response: HttpResponse = self.client.get(self.url)
        self.assertRedirects(
            response, log_in_url_for(self.url), status_code=302, target_status_code=200
        )

    def test_get_creates_default_config_and_renders_template(self) -> None:
        _ = self.client.login(username=self.user.username, password=PASSWORD)
        self.assertEqual(ProjectPolicyConfig.objects.count(), 0)

        response: HttpResponse = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "define_policies.html")
        self.assertEqual(ProjectPolicyConfig.objects.count(), 1)

    def test_get_for_other_users_project_returns_404(self) -> None:
        other_user: User = create_superuser()  # janedoe
        _ = self.client.login(username=other_user.username, password=PASSWORD)

        response: HttpResponse = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

    def test_get_for_nonexistent_project_returns_404(self) -> None:
        _ = self.client.login(username=self.user.username, password=PASSWORD)
        missing_url: str = reverse("policies", kwargs={"project_id": 9999})

        response: HttpResponse = self.client.get(missing_url)
        self.assertEqual(response.status_code, 404)

    def test_post_valid_data_persists_to_database_and_redirects(self) -> None:
        _ = self.client.login(username=self.user.username, password=PASSWORD)

        response: HttpResponse = self.client.post(
            self.url, data=self.valid_post_data, follow=True
        )

        self.assertRedirects(
            response, reverse("dashboard"), status_code=302, target_status_code=200
        )
        self.assertIn("Allocation policy configurations saved.", messages_in(response))

        config: ProjectPolicyConfig = ProjectPolicyConfig.objects.get(
            project=self.project
        )
        self.assertEqual(config.min_team_size, 4)
        self.assertEqual(config.max_team_size, 6)
        self.assertTrue(config.team_size_hard_condition)
        self.assertEqual(config.gender_priority, 90)
        self.assertFalse(config.gender_hard_condition)
        self.assertEqual(config.ambition_priority, 30)

    def test_post_invalid_data_does_not_overwrite_database(self) -> None:
        _ = self.client.login(username=self.user.username, password=PASSWORD)
        invalid_data: dict[str, Any] = {
            **self.valid_post_data,
            "min_team_size": 8,
            "max_team_size": 3,
        }

        response: HttpResponse = self.client.post(self.url, data=invalid_data)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "define_policies.html")
        config: ProjectPolicyConfig = ProjectPolicyConfig.objects.get(
            project=self.project
        )
        self.assertEqual(config.min_team_size, 3)
