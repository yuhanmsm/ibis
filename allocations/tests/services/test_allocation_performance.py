import time
from collections import Counter

from django.test import SimpleTestCase

from allocations.tests.services.helpers import make_cohort

from allocations.services.allocation_generator import (
    generate_allocation,
    AllocationStatus,
)

from allocations.services.team_size_policy import TeamSizePolicy
from allocations.services.gender_policy import GenderRepresentationPolicy
from allocations.services.attainment_policy import AttainmentPolicy
from allocations.services.ethnicity_policy import EthnicityDiversityPolicy
from allocations.services.additional_attributes_policy import (
    AdditionalAttributesPolicy,
)


class AllocationPerformanceTests(SimpleTestCase):

    def test_300_students_with_all_reference_policies(self):

        # Step 1: Generate 300 synthetic students.
        students = make_cohort(300, seed=42)

        # Step 2: Define all five reference policy families.
        policies = [
            # Hard condition
            TeamSizePolicy(
                min_size=4,
                max_size=5,
                priority=100,
                hard_condition=True
            ),

            # Soft conditions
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
                priority=30,
                hard_condition=False
            ),

            AdditionalAttributesPolicy(
                attribute="ambition",
                priority=10,
                hard_condition=False
            )
        ]

        # Step 3: Measure the complete allocation process.
        start = time.perf_counter()
        result = generate_allocation(
            students=students,
            policies=policies,
            time_limit=15,
            seed=42
        )

        elapsed = time.perf_counter() - start

        # Step 4: Check the 30-second requirement.
        self.assertLess(
            elapsed,
            30,
            f"Allocation took too long: {elapsed:.2f} seconds."
        )

        self.assertLess(result.time_taken, 30)

        # Step 5: Check that allocation was successful.
        self.assertEqual(
            result.status,
            AllocationStatus.SUCCESS,
            result.message
        )

        # Step 6: Check that every student is allocated exactly once.
        expected_emails = Counter(
            student.email for student in students
        )

        allocated_emails = Counter(
            student.email
            for team in result.teams
            for student in team.members
        )

        self.assertEqual(allocated_emails, expected_emails)
        # Step 7: Check team sizes.
        for team in result.teams:
            self.assertGreaterEqual(len(team.members), 4)
            self.assertLessEqual(len(team.members), 5)

        # Step 8: Check that all five policies were evaluated.
        self.assertEqual(
            len(result.outcomes),
            len(policies)
        )

        # Step 9: Check that all hard policies are satisfied.
        hard_outcomes = [
            outcome
            for outcome in result.outcomes
            if outcome.policy.hard_condition
        ]

        self.assertTrue(
            all(outcome.evaluation.satisfied for outcome in hard_outcomes)
        )

        # Step 10: Check that a soft score was calculated.
        self.assertIsNotNone(result.soft_score)

