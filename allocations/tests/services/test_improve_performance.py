import random
import time

from django.test import SimpleTestCase

from allocations.tests.services.helpers import make_cohort
from allocations.services.allocation_generator import (
    improve,
    evaluate,
    plan_team_sizes,
    make_initial_teams,
)

from allocations.services.gender_policy import GenderRepresentationPolicy
from allocations.services.attainment_policy import AttainmentPolicy
from allocations.services.team_size_policy import TeamSizePolicy
from allocations.services.ethnicity_policy import EthnicityDiversityPolicy
from allocations.services.additional_attributes_policy import (
    AdditionalAttributesPolicy,
)

class ImprovePerformanceTests(SimpleTestCase):
    def test_improve_with_300_students(self):

        students = make_cohort(300, seed=42)
        rng = random.Random(42)

        sizes = plan_team_sizes(
            number_of_students=300,
            min_size=4,
            max_size=5
        )
        self.assertIsNotNone(sizes)

        # Create initial teams.
        teams = make_initial_teams(
            students,
            sizes,
            rng
        )
        # Define all currently implemented reference policies.
        policies = [
            TeamSizePolicy(
                min_size=4,
                max_size=5,
                priority=100,
                hard_condition=True
            ),

            GenderRepresentationPolicy(
                priority=100,
                hard_condition=False
            ),

            AttainmentPolicy(
                priority=50,
                max_spread=100,
                hard_condition=False
            ),

            EthnicityDiversityPolicy(
                min_categories=2,
                priority=25,
                hard_condition=False
            ),

            AdditionalAttributesPolicy(
                attribute="ambition",
                priority=25,
                hard_condition=False
            )
        ]
        # Start measuring execution time.
        start = time.perf_counter()
        # Set a 2-second improvement deadline.
        deadline = time.monotonic() + 2.0

        # Improve the allocation.
        improved_teams = improve(
            teams,
            policies,
            rng,
            deadline
        )

        elapsed = time.perf_counter() - start
        # Check performance.
        self.assertLess(elapsed, 3.5)

        # Check that all 300 students are allocated once.
        allocated_students = [
            student.email
            for team in improved_teams
            for student in team.members
        ]

        self.assertEqual(len(allocated_students), 300)
        self.assertEqual(len(set(allocated_students)), 300)

        # Check hard constraints.
        final_evaluation = evaluate(
            improved_teams,
            policies
        )
        self.assertEqual(
            final_evaluation.hard_violations,
            0
        )
        # Check team sizes.
        for team in improved_teams:
            self.assertGreaterEqual(len(team.members), 4)
            self.assertLessEqual(len(team.members), 5)
