from django.test import TestCase

from allocations.models import AllocationRun, Project, ProjectPolicyConfig, Student, Team
from allocations.services.allocation_runs import run_allocation, student_to_data
from allocations.tests.helpers import create_user

TIME_LIMIT = 0.2   # short, so the tests run quickly


class RunAllocationTestCase(TestCase):
    """Tests of run_allocation(), which connects the generator to the database."""

    def setUp(self):
        self.project = Project.objects.create(name="SEG", owner=create_user())
        # Only team size switched on, so tests control exactly which rules apply
        self.config = ProjectPolicyConfig.objects.create(
            project=self.project,
            min_team_size=4, max_team_size=5, team_size_hard_condition=True,
            gender_priority=0, prior_attainment_priority=0, ethnicity_diversity_priority=0,
        )

    def add_students(self, number, gender=0):
        for i in range(number):
            Student.objects.create(
                project=self.project, first_name="Test", last_name=f"Student{i}",
                email=f"s{self.project.students.count()}@example.org",
                gender=gender, c_score=50 + i,
            )

    def test_student_to_data_copies_every_field(self):
        student = Student.objects.create(
            project=self.project, first_name="Ada", last_name="Lovelace",
            email="ada@example.org", gender=1, ethnicity=4, c_score=88, ambition=2, schedule=1,
        )
        data = student_to_data(student)
        self.assertEqual(
            (data.first_name, data.last_name, data.email, data.gender,
             data.ethnicity, data.c_score, data.ambition, data.schedule),
            ("Ada", "Lovelace", "ada@example.org", 1, 4, 88, 2, 1),
        )

    def test_successful_run_puts_every_student_in_a_team(self):
        self.add_students(23)
        run = run_allocation(self.project, time_limit=TIME_LIMIT, seed=1)
        self.assertEqual(run.status, AllocationRun.Status.SUCCESS)
        self.assertFalse(self.project.students.filter(team=None).exists())
        for team in self.project.teams.all():
            self.assertTrue(4 <= team.members.count() <= 5)

    def test_successful_run_stores_teams_and_outcomes(self):
        self.add_students(23)
        run = run_allocation(self.project, time_limit=TIME_LIMIT, seed=1)
        run.refresh_from_db()
        emails = [email for team in run.teams_snapshot for email in team["members"]]
        self.assertEqual(sorted(emails), sorted(s.email for s in self.project.students.all()))
        self.assertEqual(run.outcomes[0]["name"], "Team size policy")
        self.assertTrue(run.outcomes[0]["hard"])
        self.assertTrue(run.outcomes[0]["satisfied"])

    def test_impossible_team_size_saves_run_but_no_teams(self):
        self.add_students(7)
        run = run_allocation(self.project, time_limit=TIME_LIMIT, seed=1)
        self.assertEqual(run.status, AllocationRun.Status.INFEASIBLE)
        self.assertIn("7 students", run.message)
        self.assertEqual(Team.objects.count(), 0)
        self.assertEqual(AllocationRun.objects.count(), 1)

    def test_not_found_run_keeps_previous_teams(self):
        """A failed run must not wipe out the teams of an earlier successful run."""
        self.add_students(5, gender=2)
        first = run_allocation(self.project, time_limit=TIME_LIMIT, seed=1)
        self.assertTrue(first.is_success)
        previous_team_ids = set(Team.objects.values_list("id", flat=True))


        self.add_students(1, gender=1)
        self.add_students(4, gender=2)
        self.config.min_team_size = self.config.max_team_size = 5
        self.config.gender_priority = 100
        self.config.gender_hard_condition = True
        self.config.save()

        second = run_allocation(self.project, time_limit=TIME_LIMIT, seed=1)
        self.assertEqual(second.status, AllocationRun.Status.NOT_FOUND)
        self.assertEqual(second.teams_snapshot, [])
        self.assertEqual(set(Team.objects.values_list("id", flat=True)), previous_team_ids)

    def test_new_successful_run_replaces_old_teams(self):
        self.add_students(20)
        run_allocation(self.project, time_limit=TIME_LIMIT, seed=1)
        run_allocation(self.project, time_limit=TIME_LIMIT, seed=2)
        self.assertEqual(self.project.teams.count(), 4)   # 20 students, teams of 5
        self.assertEqual(self.project.runs.count(), 2)

    def test_snapshot_does_not_change_when_policy_is_edited(self):
        self.add_students(20)
        run = run_allocation(self.project, time_limit=TIME_LIMIT, seed=1)
        self.config.max_team_size = 9
        self.config.save()
        run.refresh_from_db()
        self.assertEqual(run.policy_snapshot["max_team_size"], 5)

    def test_policy_without_team_size_rule_is_reported(self):
        self.add_students(10)
        self.config.team_size_priority = 0
        self.config.team_size_hard_condition = False
        self.config.save()
        run = run_allocation(self.project, time_limit=TIME_LIMIT)
        self.assertEqual(run.status, AllocationRun.Status.INFEASIBLE)
        self.assertIn("team size", run.message)