from django.test import TestCase

from allocations.services.ethnicity_policy import EthnicityDiversityPolicy
from allocations.tests.helpers import make_team

class EthnicityDiversityPolicyTestCase(TestCase):
    def setUp(self):
        self.policy = EthnicityDiversityPolicy()

    def test_soft_condition_by_default(self):
        self.assertFalse(EthnicityDiversityPolicy().hard_condition)

    def test_default_min_category_is_two(self):
        self.assertEqual(EthnicityDiversityPolicy().min_categories, 2)

    def test_min_categories_below_two_is_rejected(self):
        for value in (1, 0, -1):
            with self.subTest(min_categories=value):
                with self.assertRaises(ValueError):
                    EthnicityDiversityPolicy(min_categories=value)

    def test_negative_priority_is_rejected(self):
        with self.assertRaises(ValueError):
            EthnicityDiversityPolicy(priority=-1)

    def test_two_different_groups_satisty_the_policy(self):
        result = self.policy.evaluate_teams([make_team(name="Team 1", ethnicities=(1, 2))])
        self.assertTrue(result.satisfied)
        self.assertEqual(result.score, 1.0)

    def test_single_group_team_is_flagged(self):
        for ethnicities in ((1,1), (4,4,4,4), (5,5,5)):
            with self.subTest(ethnicities=ethnicities):
                result = self.policy.evaluate_teams([make_team(name="Team 1", ethnicities=ethnicities)])
                self.assertEqual(len(result.violations), 1)
                self.assertLess(result.score, 1.0)

    def test_violation_names_team_and_counts(self):
        message = self.policy.evaluate_teams([make_team("Team 3", ethnicities=(4,4,4,4))]).violations[0].message
        self.assertIn("Team 3", message)
        self.assertIn("1", message)
        self.assertIn("4", message)
        self.assertIn("2", message)

    def test_exact_score_for_single_group_team(self):
        result = self.policy.evaluate_teams([make_team(name="Team 1", ethnicities=(4,4,4,4))])
        self.assertEqual(result.score, 0.5)

    def test_every_category_counts_as_a_group(self):
        for pair in ((1,2), (1,3), (1,4), (1,5), (2,3), (4,5)):
            with self.subTest(pair=pair):
                self.assertTrue(
                    self.policy.evaluate_teams([make_team(name="Team 1", ethnicities=pair)]).satisfied
                )

    def test_more_than_minimum_group_is_fine(self):
        result = self.policy.evaluate_teams([make_team("Team 1", ethnicities=(1,2,3,4,5))])
        self.assertTrue(result.satisfied)
        self.assertEqual(result.score, 1.0)

    def test_undisclosed_is_not_counted(self):
        result = self.policy.evaluate_teams([make_team("Team 1", ethnicities=(1,1,5))])
        self.assertTrue(result.satisfied)

    def test_undisclosed_does_not_hide_a_real_mix(self):
        result = self.policy.evaluate_teams([make_team(name="Team 1", ethnicities=(1,2,5,5))])
        self.assertTrue(result.satisfied)

    def test_team_with_fewer_than_two_disclosed_is_not_judged(self):
        for ethnicities in ((1,0,0,0), (0,0,0,0), (1,), ()):
            with self.subTest(ethnicities=ethnicities):
                result = self.policy.evaluate_teams([make_team("Team 1", ethnicities=ethnicities)])
                self.assertTrue(result.satisfied)
                self.assertEqual(result.score, 1.0)

    def test_requirement_is_capped_by_disclosed_students(self):
        policy = EthnicityDiversityPolicy(min_categories=3)
        self.assertTrue(policy.evaluate_teams([make_team(name="Team 1", ethnicities=(1,2))]).satisfied)

    def test_higher_minimum_is_enforced_when_enough_students_disclosed(self):
        policy = EthnicityDiversityPolicy(min_categories=3)
        result = policy.evaluate_teams([make_team(name="Team 1", ethnicities=(1,1,2,2))])
        self.assertEqual(len(result.violations), 1)
        self.assertAlmostEqual(result.score, 2/3)
        self.assertTrue(
            policy.evaluate_teams([make_team(name="Team 1", ethnicities=(1,2,3,3))]).satisfied
        )

    def test_other_student_attributes_do_not_affect_result(self):
        team = make_team(name="Team 1", ethnicities=(1,1), genders=(1,2), c_scores=(50, 90))
        self.assertEqual(len(self.policy.evaluate_teams([team]).violations), 1)

    def test_does_not_mutate_team(self):
        team = make_team(name="Team 1", ethnicities=(1,1,2))
        before = list(team.members)
        self.policy.evaluate_teams([team])
        self.assertEqual(team.members, before)

    def test_all_diverse_teams_satisfied(self):
        teams = [
            make_team(name="A", ethnicities=(1,2,3,4)),
            make_team(name="B", ethnicities=(4,4,1,1)),
        ]
        result = self.policy.evaluate_teams(teams)
        self.assertTrue(result.satisfied)
        self.assertEqual(result.score, 1.0)

    def test_violation_count_matches_number_of_not_diverse_teams(self):
        teams = [
            make_team(name="A", ethnicities=(1,2)),
            make_team(name="B", ethnicities=(4,4)),
            make_team(name="C", ethnicities=(3,3,3)),
            make_team(name="D", ethnicities=(1,4)),
        ]
        result = self.policy.evaluate_teams(teams)
        self.assertEqual(len(result.violations), 2)

    def test_each_violation_names_its_own_team(self):
        teams = [
            make_team(name="A", ethnicities=(1,2)),
            make_team(name="B", ethnicities=(4,4)),
            make_team(name="C", ethnicities=(3,3)),
        ]
        messages = [violation.message for violation in self.policy.evaluate_teams(teams).violations]
        self.assertEqual(len(messages), 2)
        self.assertIn("B", messages[0])
        self.assertIn("C", messages[1])

    def test_score_is_between_zero_and_one(self):
        cases = ((), (1,), (1,1), (1,2), (1,1,0), (0,0), (1,2,3,4,5))
        for ethnicities in cases:
            with self.subTest(ethnicities=ethnicities):
                score = self.policy.evaluate_teams(
                    [make_team(name="Team 1", ethnicities=ethnicities)]
                ).score
                self.assertTrue(0.0 <= score <= 1.0)

    def test_empty_allocation_scores_one(self):
        result = self.policy.evaluate_teams([])
        self.assertEqual(result.score, 1.0)
        self.assertTrue(result.satisfied)

    def test_no_judged_teams_scores_one(self):
        teams = [
            make_team(name="A", ethnicities=(0,0,0)), 
            make_team(name="B", ethnicities=(1,)),
        ]
        result = self.policy.evaluate_teams(teams)
        self.assertEqual(result.score, 1.0)
        self.assertTrue(result.satisfied)

    def test_score_is_average_of_judged_teams(self):
        teams = [
            make_team(name="A", ethnicities=(1,2)),
            make_team(name="B", ethnicities=(4,4)),
        ]
        self.assertEqual(self.policy.evaluate_teams(teams).score, 0.75)

    def test_unjudged_teams_do_not_affect_score(self):
        teams = [
            make_team(name="A", ethnicities=(4,4)),
            make_team(name="B", ethnicities=(0,0,0,0)),
        ]
        result = self.policy.evaluate_teams(teams)
        self.assertEqual(result.score, 0.5)
        self.assertEqual(len(result.violations), 1)

    def test_team_order_does_not_change_score(self):
        teams = [
            make_team(name="A", ethnicities=(1,2)),
            make_team(name="B", ethnicities=(4,4)),
            make_team(name="C", ethnicities=(3,3,3)),
        ]
        teams_evaluation = self.policy.evaluate_teams(teams)
        teams_backwards_evaluation = self.policy.evaluate_teams(list(reversed(teams)))
        self.assertAlmostEqual(teams_evaluation.score, teams_backwards_evaluation.score)
        self.assertEqual(len(teams_evaluation.violations), len(teams_backwards_evaluation.violations))