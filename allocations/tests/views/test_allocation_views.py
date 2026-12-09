"""Tests of the views in allocations/views/allocation_views.py."""

from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from allocations.models import AllocationRun, Project, ProjectPolicyConfig, Student
from allocations.tests.helpers import PASSWORD, create_user, log_in_url_for, messages_in


class GenerateAllocationViewTestCase(TestCase):
    def setUp(self):
        self.user = create_user()
        self.project = Project.objects.create(name="SEG", owner=self.user)
        ProjectPolicyConfig.objects.create(
            project=self.project, min_team_size=4, max_team_size=5,
            gender_priority=0, prior_attainment_priority=0, ethnicity_diversity_priority=0,
        )
        self.url = reverse("generate_allocation", args=[self.project.id])
        self.client.login(username=self.user.username, password=PASSWORD)

    def add_students(self, number):
        for i in range(number):
            Student.objects.create(project=self.project, first_name="Test",
                                   last_name=f"S{i}", email=f"s{i}@example.org")

    def post(self):
       
        with patch("allocations.services.allocation_runs.DEFAULT_TIME_LIMIT", 0.2):
            return self.client.post(self.url, follow=True)

    def test_url(self):
        self.assertEqual(self.url, f"/dashboard/{self.project.id}/generate/")

    def test_get_is_not_allowed(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)

    def test_must_be_logged_in(self):
        self.client.logout()
        response = self.client.post(self.url)
        self.assertRedirects(response, log_in_url_for(self.url))

    def test_cannot_generate_for_another_users_project(self):
        other = Project.objects.create(name="Other", owner=create_user("janedoe"))
        response = self.client.post(reverse("generate_allocation", args=[other.id]))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(AllocationRun.objects.count(), 0)

    def test_successful_generation_saves_run_and_teams(self):
        self.add_students(20)
        response = self.post()
        run = AllocationRun.objects.get(project=self.project)
        self.assertRedirects(
            response,
            reverse(
                "run_detail",
                args=[self.project.id, run.id],
            ),
        )
        self.assertEqual(self.project.runs.count(), 1)
        self.assertTrue(self.project.runs.first().is_success)
        self.assertFalse(self.project.students.filter(team=None).exists())
        self.assertTrue(any("SEG:" in message for message in messages_in(response)))

    def test_impossible_allocation_is_reported(self):
        self.add_students(7)
        response = self.post()
        run = self.project.runs.first()
        self.assertEqual(run.status, AllocationRun.Status.INFEASIBLE)
        self.assertFalse(self.project.teams.exists())
        self.assertTrue(any("7 students" in message for message in messages_in(response)))

    def test_project_without_students_is_reported(self):
        response = self.post()
        self.assertEqual(AllocationRun.objects.count(), 0)
        self.assertTrue(any("no students" in message for message in messages_in(response)))

    def test_dashboard_shows_generate_button(self):
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, self.url)
