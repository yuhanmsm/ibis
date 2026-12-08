from typing import Any, override

from django.test import TestCase

from allocations.forms import PolicyForm
from allocations.models import Project, ProjectPolicyConfig, User
from allocations.tests.helpers import create_user


class PolicyFormTestCase(TestCase):
    @override
    def setUp(self) -> None:
        # Creates `johndoe` so associated project can be assigned to the staff member
        self.user: User = create_user()
        self.project: Project = Project.objects.create(
            name="Test Project", owner=self.user
        )
        self.config: ProjectPolicyConfig = ProjectPolicyConfig.objects.create(
            project=self.project
        )
        self.valid_data: dict[str, Any] = {
            "min_team_size": 4,
            "max_team_size": 5,
            "team_size_priority": 100,
            "team_size_hard_condition": True,
            "gender_priority": 85,
            "gender_hard_condition": False,
            "ethnicity_diversity_min_categories": 3,
            "ethnicity_diversity_priority": 70,
            "ethnicity_diversity_hard_condition": False,
            "prior_attainment_max_spread": 15,
            "prior_attainment_priority": 60,
            "prior_attainment_hard_condition": False,
            "ambition_priority": 25,
            "ambition_hard_condition": False,
            "schedule_priority": 10,
            "schedule_hard_condition": False,
        }

    def test_form_excludes_project_field(self) -> None:
        form = PolicyForm(instance=self.config)
        self.assertNotIn("project", form.fields)
        self.assertIn("min_team_size", form.fields)
        self.assertIn("team_size_hard_condition", form.fields)

    def test_valid_form_updates_config_in_database(self) -> None:
        form = PolicyForm(data=self.valid_data, instance=self.config)
        self.assertTrue(form.is_valid(), msg=form.errors)

        saved_config: ProjectPolicyConfig = form.save()
        self.config.refresh_from_db()

        self.assertEqual(saved_config.id, self.config.id)
        self.assertEqual(self.config.min_team_size, 4)
        self.assertEqual(self.config.max_team_size, 5)
        self.assertEqual(self.config.gender_priority, 85)
        self.assertEqual(self.config.ambition_priority, 25)

    def test_min_team_size_greater_than_max_team_size_is_invalid(self) -> None:
        self.valid_data["min_team_size"] = 6
        self.valid_data["max_team_size"] = 4

        form = PolicyForm(data=self.valid_data, instance=self.config)

        self.assertFalse(form.is_valid())
        self.assertIn("max_team_size", form.errors)

    def test_min_team_size_equal_to_max_team_size_is_valid(self) -> None:
        self.valid_data["min_team_size"] = 4
        self.valid_data["max_team_size"] = 4

        form = PolicyForm(data=self.valid_data, instance=self.config)
        self.assertTrue(form.is_valid())

    def test_priority_above_100_is_invalid(self) -> None:
        self.valid_data["gender_priority"] = 101

        form = PolicyForm(data=self.valid_data, instance=self.config)

        self.assertFalse(form.is_valid())
        self.assertIn("gender_priority", form.errors)

    def test_negative_priority_is_invalid(self) -> None:
        self.valid_data["gender_priority"] = -1

        form = PolicyForm(data=self.valid_data, instance=self.config)

        self.assertFalse(form.is_valid())
        self.assertIn("gender_priority", form.errors)

    def test_blank_priority_is_invalid(self) -> None:
        self.valid_data["gender_priority"] = ""

        form = PolicyForm(data=self.valid_data, instance=self.config)

        self.assertFalse(form.is_valid())
        self.assertIn("gender_priority", form.errors)
