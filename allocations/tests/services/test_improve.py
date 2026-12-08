import random
import time
from collections import Counter

from django.test import SimpleTestCase

from allocations.services.allocation_data import StudentData, TeamData
from allocations.services.allocation_generator import (
    improve,
    evaluate,
)
from allocations.services.gender_policy import GenderRepresentationPolicy
from allocations.services.attainment_policy import AttainmentPolicy
from allocations.services.team_size_policy import TeamSizePolicy

class ImproveTests(SimpleTestCase):
    def setUp(self):
        """Create students, teams and policies for testing."""
        self.students = [
            StudentData(
                first_name=f"Student{i}",
                last_name="Test",
                email=f"student{i}@example.test",
                gender=(i % 2) + 1,
                ethnicity=(i % 5) + 1,
                c_score=(i * 12) % 101
            )
            for i in range(8)
        ]
        self.teams = [
            TeamData(
                name="Team 1",
                members=self.students[:4].copy()
            ),
            TeamData(
                name="Team 2",
                members=self.students[4:].copy()
            )
        ]
        self.policies = [
            GenderRepresentationPolicy(priority=10),
            AttainmentPolicy(
                priority=5,
                max_spread=40
            ),
            TeamSizePolicy(
                min_size=4,
                max_size=4,
                priority=100,
                hard_condition=True
            )
        ]
        self.rng = random.Random(42)
    def get_team_emails(self, teams):
        """Return student emails grouped by team."""

        return [
            [student.email for student in team.members]
            for team in teams
        ]
    def test_every_student_is_allocated_exactly_once(self):

        result = improve(
            self.teams,
            self.policies,
            self.rng,
            time.monotonic() + 0.05
        )
        original_emails = Counter(
            student.email
            for student in self.students
        )
        allocated_emails = Counter(
            student.email
            for team in result
            for student in team.members
        )
        self.assertEqual(allocated_emails, original_emails)

    def test_team_sizes_do_not_change(self):
        original_sizes = [
            len(team.members)
            for team in self.teams
        ]
        result = improve(
            self.teams,
            self.policies,
            self.rng,
            time.monotonic() + 0.05
        )
        improved_sizes = [
            len(team.members)
            for team in result
        ]
        self.assertEqual(improved_sizes, original_sizes)

    def test_original_teams_are_not_modified(self):
        original_teams = self.get_team_emails(self.teams)
        improve(
            self.teams,
            self.policies,
            self.rng,
            time.monotonic() + 0.05
        )
        unchanged_teams = self.get_team_emails(self.teams)
        self.assertEqual(original_teams, unchanged_teams)

    def test_improved_allocation_is_not_worse(self):
        initial_evaluation = evaluate(
            self.teams,
            self.policies
        )
        result = improve(
            self.teams,
            self.policies,
            self.rng,
            time.monotonic() + 0.05
        )
        final_evaluation = evaluate(
            result,
            self.policies
        )
        self.assertLessEqual(
            final_evaluation.hard_violations,
            initial_evaluation.hard_violations
        )
        if (
            final_evaluation.hard_violations
            == initial_evaluation.hard_violations
        ):
            self.assertGreaterEqual(
                final_evaluation.soft_score,
                initial_evaluation.soft_score
            )
            
    def test_improve_returns_copy_of_teams(self):
        result = improve(
            self.teams,
            self.policies,
            self.rng,
            time.monotonic() - 1
        )
        self.assertIsNot(result, self.teams)
        for original, improved in zip(self.teams, result):
            self.assertIsNot(original, improved)
            self.assertIsNot(original.members, improved.members)

    def test_expired_deadline_returns_initial_allocation(self):
        original_teams = self.get_team_emails(self.teams)
        result = improve(
            self.teams,
            self.policies,
            self.rng,
            time.monotonic() - 1
        )
        result_teams = self.get_team_emails(result)
        self.assertEqual(result_teams, original_teams)

    def test_handles_only_one_non_empty_team(self):
        teams = [
            TeamData(
                name="Team 1",
                members=self.students.copy()
            ),
            TeamData(
                name="Team 2",
                members=[]
            )
        ]
        result = improve(
            teams,
            self.policies,
            self.rng,
            time.monotonic() + 1
        )
        self.assertEqual(
            len(result[0].members),
            len(self.students)
        )

        self.assertEqual(len(result[1].members), 0)
        self.assertIsNot(result, teams)
