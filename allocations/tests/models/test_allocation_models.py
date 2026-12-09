from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from allocations.models import (
    AllocationRun,
    Project,
    ProjectPolicyConfig,
    Student,
    Team,
    User,
)
from allocations.services.additional_attributes_policy import AdditionalAttributesPolicy
from allocations.services.attainment_policy import AttainmentPolicy
from allocations.services.ethnicity_policy import EthnicityDiversityPolicy
from allocations.services.gender_policy import GenderRepresentationPolicy
from allocations.services.team_size_policy import TeamSizePolicy
from allocations.tests.helpers import create_user


class ProjectModelTestCase(TestCase):
    """Tests of the Project model."""

    def setUp(self):
        """Create the required user & project models."""
        self.owner: User = create_user()
        self.project: Project = Project.objects.create(
            name="Ibis", owner=self.owner
        )

    def assert_project_is_valid(self):
        try:
            self.project.full_clean()
        except ValidationError:
            self.fail("The project should be valid.")

    def assert_project_is_invalid(self):
        with self.assertRaises(ValidationError):
            self.project.full_clean()

    def test_valid_project(self):
        self.assert_project_is_valid()

    def test_name_must_not_be_blank(self):
        self.project.name = ""
        self.assert_project_is_invalid()

    def test_name_must_not_exceed_50_characters(self):
        self.project.name = "x" * 51
        self.assert_project_is_invalid()

    def test_str_returns_project_name(self):
        self.assertEqual(str(self.project), "Ibis")

    def test_created_at_is_set_when_project_is_created(self):
        before = timezone.now()
        project = Project.objects.create(name="New", owner=self.owner)
        after = timezone.now()
        self.assertLessEqual(before, project.created_at)
        self.assertLessEqual(project.created_at, after)

    def test_created_at_does_not_change_when_project_is_saved_again(self):
        created_at = self.project.created_at
        self.project.name = "Renamed"
        self.project.save()
        self.project.refresh_from_db()
        self.assertEqual(self.project.created_at, created_at)


class ProjectPolicyConfigModelTestCase(TestCase):
    """Tests of the ProjectPolicyConfig model and its to_allocation_policies method."""

    def setUp(self):
        self.owner: User = create_user()
        self.project: Project = Project.objects.create(
            name="Ibis", owner=self.owner
        )
        self.config: ProjectPolicyConfig = ProjectPolicyConfig.objects.create(
            project=self.project
        )

    def assert_config_is_valid(self):
        try:
            self.config.full_clean()
        except ValidationError:
            self.fail("The policy config should be valid.")

    def assert_config_is_invalid(self):
        with self.assertRaises(ValidationError):
            self.config.full_clean()

    def test_default_config_is_valid(self):
        self.assert_config_is_valid()

    def test_priority_above_100_is_invalid(self):
        self.config.gender_priority = 101
        self.assert_config_is_invalid()

    def test_min_team_size_must_be_at_least_1(self):
        self.config.min_team_size = 0
        self.assert_config_is_invalid()

    def test_min_ethnicity_categories_must_be_at_least_2(self):
        self.config.ethnicity_diversity_min_categories = 1
        self.assert_config_is_invalid()

    def test_project_cannot_have_two_policy_configs(self):
        with self.assertRaises(IntegrityError):
            _ = ProjectPolicyConfig.objects.create(project=self.project)

    def test_to_allocation_policies_returns_enabled_default_policies(self):
        policies = self.config.to_allocation_policies()
        policy_types = [type(p) for p in policies]

        self.assertEqual(
            policy_types,
            [
                TeamSizePolicy,
                GenderRepresentationPolicy,
                AttainmentPolicy,
                EthnicityDiversityPolicy,
            ],
        )

    def test_to_allocation_policies_includes_additional_attributes_when_priority_positive(
        self,
    ):
        self.config.ambition_priority = 40
        self.config.schedule_priority = 25
        policies = self.config.to_allocation_policies()

        additional = [p for p in policies if isinstance(p, AdditionalAttributesPolicy)]
        self.assertEqual(len(additional), 2)
        self.assertEqual({p.attribute for p in additional}, {"ambition", "schedule"})

    def test_to_allocation_policies_keeps_zero_priority_policy_when_hard_condition(
        self,
    ):
        self.config.gender_priority = 0
        self.config.gender_hard_condition = True
        policies = self.config.to_allocation_policies()

        self.assertTrue(
            any(isinstance(p, GenderRepresentationPolicy) for p in policies)
        )


class StudentAndTeamModelTestCase(TestCase):
    """Tests of the Student and Team models and their relationships."""

    def setUp(self):
        self.owner: User = create_user()
        self.project: Project = Project.objects.create(name="Ibis", owner=self.owner)
        self.student: Student = Student.objects.create(
            project=self.project,
            first_name="Foo",
            last_name="Bar",
            email="foo@example.org",
        )

    def test_valid_student_with_nullable_fields_unset(self):
        self.student.full_clean()
        self.assertIsNone(self.student.team)
        self.assertIsNone(self.student.c_score)

    def test_student_email_must_be_valid_format(self):
        self.student.email = "not-an-email"
        with self.assertRaises(ValidationError):
            self.student.full_clean()

    def test_duplicate_student_email_in_same_project_raises_integrity_error(self):
        with self.assertRaises(IntegrityError):
            _ = Student.objects.create(
                project=self.project,
                first_name="Foo",
                last_name="Baz",
                email="foo@example.org",
            )

    def test_same_student_email_allowed_in_different_projects(self):
        other_project = Project.objects.create(name="Other Project", owner=self.owner)
        other_student = Student.objects.create(
            project=other_project,
            first_name="Foo",
            last_name="Baz",
            email="foo@example.org",
        )
        self.assertEqual(Student.objects.filter(email="foo@example.org").count(), 2)
        self.assertNotEqual(self.student, other_student)

    def test_team_members_reverse_relation_and_set_null_on_delete(self):
        team = Team.objects.create(project=self.project, name="Team 1")
        self.student.team = team
        self.student.save()

        self.assertEqual(list(team.members.all()), [self.student])

        _ = team.delete()
        self.student.refresh_from_db()
        self.assertIsNone(self.student.team)
        
class AllocationRunModelTestCase(TestCase):
    """Tests of the AllocationRun model."""

    def setUp(self):
        self.project = Project.objects.create(name="Ibis", owner=create_user())

    def make_run(self, status=AllocationRun.Status.SUCCESS, **fields):
        return AllocationRun.objects.create(
            project=self.project, status=status, message="Done.", **fields
        )

    def test_valid_run(self):
        run = self.make_run()
        try:
            run.full_clean()
        except ValidationError:
            self.fail("The run should be valid.")

    def test_status_must_be_a_known_value(self):
        run = self.make_run(status="nonsense")
        with self.assertRaises(ValidationError):
            run.full_clean()

    def test_is_success(self):
        self.assertTrue(self.make_run().is_success)
        self.assertFalse(self.make_run(AllocationRun.Status.NOT_FOUND).is_success)

    def test_snapshots_default_to_empty(self):
        run = self.make_run()
        self.assertEqual(run.policy_snapshot, {})
        self.assertEqual(run.outcomes, [])
        self.assertEqual(run.teams_snapshot, [])

    def test_json_fields_round_trip(self):
        outcomes = [{"name": "Gender", "hard": False, "priority": 80, "score": 0.9,
                     "satisfied": False, "violations": ["Team 1 has only one Woman student."]}]
        run = self.make_run(outcomes=outcomes, policy_snapshot={"gender_priority": 80})
        run.refresh_from_db()
        self.assertEqual(run.outcomes, outcomes)
        self.assertEqual(run.policy_snapshot, {"gender_priority": 80})

    def test_newest_runs_come_first(self):
        first = self.make_run()
        second = self.make_run()
        self.assertEqual(list(self.project.runs.all()), [second, first])

    def test_runs_are_deleted_with_their_project(self):
        self.make_run()
        self.project.delete()
        self.assertEqual(AllocationRun.objects.count(), 0)