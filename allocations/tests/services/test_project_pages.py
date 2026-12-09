from django.test import TestCase
from django.urls import reverse

from allocations.models import AllocationRun, Project, Student
from django.contrib.auth import get_user_model
User = get_user_model()

class ProjectDetailTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            username="project-owner",
            email="project-owner@example.com",
            password="test-password",
            first_name="Project",
            last_name="Owner",
        )

        self.other_user = User.objects.create_user(
            username="project-other",
            email="project-other@example.com",
            password="test-password",
            first_name="Project",
            last_name="Other",
        )

        self.project = Project.objects.create(
            name="SEG",
            owner=self.owner,
        )
    def test_owner_can_view_project(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("project_detail", args=[self.project.id])
        )

        self.assertEqual(response.status_code, 200)

    def test_non_owner_cannot_view_project(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse("project_detail", args=[self.project.id])
        )

        self.assertEqual(response.status_code, 404)

    def test_missing_c_score_is_highlighted(self):
        Student.objects.create(
            project=self.project,
            first_name="Ada",
            last_name="Lovelace",
            email="ada@example.org",
            c_score=None,
        )

        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("project_detail", args=[self.project.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Missing")

    def test_zero_c_score_is_not_marked_as_missing(self):
        Student.objects.create(
            project=self.project,
            first_name="Alan",
            last_name="Turing",
            email="alan@example.org",
            c_score=0,
        )

        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("project_detail", args=[self.project.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Missing")


class RunDetailTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user(
            username="run-owner",
            email="run-owner@example.com",
            password="test-password",
            first_name="Run",
            last_name="Owner",
        )

        self.other_user = User.objects.create_user(
            username="run-other",
            email="run-other@example.com",
            password="test-password",
            first_name="Run",
            last_name="Other",
        )

        self.project = Project.objects.create(
            name="SEG",
            owner=self.owner,
        )
        self.run = self.create_run()

    def create_run(
        self,
        status=AllocationRun.Status.SUCCESS,
        outcomes=None,
        teams_snapshot=None,
    ):
        return AllocationRun.objects.create(
            project=self.project,
            status=status,
            message="Test allocation result",
            time_taken=1.25,
            soft_score=0.85,
            outcomes=outcomes or [],
            teams_snapshot=teams_snapshot or [],
        )

    def get_run_page(self, run=None):
        self.client.force_login(self.owner)

        run = run or self.run

        return self.client.get(
            reverse(
                "run_detail",
                args=[self.project.id, run.id],
            )
        )

    def test_owner_can_view_run(self):
        response = self.get_run_page()

        self.assertEqual(response.status_code, 200)

    def test_non_owner_cannot_view_run(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse(
                "run_detail",
                args=[self.project.id, self.run.id],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_run_from_another_project_cannot_be_accessed(self):
        another_project = Project.objects.create(
            name="Other project",
            owner=self.owner,
        )

        another_run = AllocationRun.objects.create(
            project=another_project,
            status=AllocationRun.Status.SUCCESS,
            message="Another project's result",
        )

        response = self.get_run_page(another_run)

        self.assertEqual(response.status_code, 404)

    def test_success_without_soft_violations_has_success_banner(self):
        run = self.create_run(
            outcomes=[
                {
                    "name": "Team size policy",
                    "hard": True,
                    "priority": 100,
                    "score": 1.0,
                    "satisfied": True,
                    "violations": [],
                }
            ]
        )

        response = self.get_run_page(run)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["banner_type"], "success")

    def test_success_with_soft_violations_has_warning_banner(self):
        run = self.create_run(
            outcomes=[
                {
                    "name": "Gender representation",
                    "hard": False,
                    "priority": 80,
                    "score": 0.5,
                    "satisfied": False,
                    "violations": [
                        "Some gender preferences were not met."
                    ],
                }
            ]
        )

        response = self.get_run_page(run)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["banner_type"], "warning")

    def test_infeasible_run_has_danger_banner(self):
        run = self.create_run(
            status=AllocationRun.Status.INFEASIBLE,
        )

        response = self.get_run_page(run)

        self.assertEqual(response.context["banner_type"], "danger")

    def test_not_found_run_has_danger_banner(self):
        run = self.create_run(
            status=AllocationRun.Status.NOT_FOUND,
        )

        response = self.get_run_page(run)

        self.assertEqual(response.context["banner_type"], "danger")

    def test_policy_violation_message_is_displayed(self):
        run = self.create_run(
            outcomes=[
                {
                    "name": "Gender representation",
                    "hard": False,
                    "priority": 80,
                    "score": 0.5,
                    "satisfied": False,
                    "violations": [
                        "Some gender preferences were not met."
                    ],
                }
            ]
        )

        response = self.get_run_page(run)

        self.assertContains(
            response,
            "Some gender preferences were not met.",
        )

    def test_team_snapshot_is_displayed(self):
        run = self.create_run(
            teams_snapshot=[
                {
                    "name": "Team 1",
                    "members": [
                        "ada@example.org",
                        "alan@example.org",
                    ],
                }
            ]
        )

        response = self.get_run_page(run)

        self.assertContains(response, "Team 1")
        self.assertContains(response, "ada@example.org")
        self.assertContains(response, "alan@example.org")

    def test_time_taken_is_displayed(self):
        response = self.get_run_page()

        self.assertContains(response, "1.25")
        self.assertContains(response, "seconds")
