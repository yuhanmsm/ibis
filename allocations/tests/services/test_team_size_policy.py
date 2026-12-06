from django.test import TestCase

from allocations.services.team_size_policy import TeamSizePolicy
from allocations.tests.helpers import make_team

class TeamSizePolicyTestCase(TestCase):
    def setUp(self):
        self.policy = TeamSizePolicy()

    def test_is_hard_condition_by_default(self):
        self.assertTrue(TeamSizePolicy().hard_condition)

    def test_hard_condition_can_be_overriden(self):
        policy = TeamSizePolicy(hard_condition=False)
        self.assertFalse(policy.hard_condition)

    def test_invalid_limits_are_rejected(self):
        for minimum_size, maximum_size in ((0,5), (-1,3), (5,4)):
            with self.subTest(min_size=minimum_size, max_size=maximum_size):
                with self.assertRaises(ValueError):
                    TeamSizePolicy(min_size=minimum_size, max_size=maximum_size)

    def test_equal_min_and_max_is_allowed(self):
        policy = TeamSizePolicy(min_size=5, max_size=5)
        self.assertTrue(policy.evaluate_teams([make_team(size=5)]).satisfied)

    def test_negative_priority_is_rejected(self):
        with self.assertRaises(ValueError):
            TeamSizePolicy(priority=-1)

    def test_satisfied_team_scores_one_with_no_violations(self):
        result = self.policy.evaluate_teams([make_team(size=4)])
        self.assertEqual(result.score, 1.0)
        self.assertEqual(result.violations, [])

    def test_violating_team_scores_zero_with_one_violation(self):
        for size in (3, 6):
            with self.subTest(size=size):
                result = self.policy.evaluate_teams([make_team(size=size)])
                self.assertEqual(result.score, 0.0)
                self.assertEqual(len(result.violations), 1)

    def test_empty_team_is_violation(self):
        result = self.policy.evaluate_teams([make_team()])
        self.assertFalse(result.satisfied)

    def test_violation_names_team_size_and_limits(self):
        message = self.policy.evaluate_teams([make_team(name="Team 7", size=3)]).violations[0].message
        self.assertIn("Team 7", message)
        self.assertIn("3", message)
        self.assertIn("4 to 5", message)

    def test_student_attributes_do_not_affect_result(self):
        team = make_team(name="Team Test", genders=(1,2,0,3), ethnicities=(0,0,1,2))
        self.assertTrue(self.policy.evaluate_teams([team]).satisfied)

    def test_respects_configured_limits(self):
        policy = TeamSizePolicy(min_size=2, max_size=3)
        cases = {1: False, 2: True, 3: True, 4: False}
        for size, outcome in cases.items():
            with self.subTest(size=size):
                self.assertEqual(policy.evaluate_teams([make_team(size=size)]).satisfied, outcome)

    def test_does_not_mutate_team(self):
        team = make_team(size=3)
        before = list(team.members)
        self.policy.evaluate_teams([team])
        self.assertEqual(team.members, before)

    def test_all_valid_teams_are_satisfied(self):
        teams = [make_team(name="A", size=4), make_team(name="B", size=5), make_team(name="C", size=4)]
        result = self.policy.evaluate_teams(teams)
        self.assertTrue(result.satisfied)
        self.assertEqual(result.score, 1.0)

    def test_violation_count_matches_number_of_bad_teams(self):
        teams = [
            make_team(name="A", size=4),
            make_team(name="B", size=2),
            make_team(name="C", size=6),
            make_team(name="D", size=5),
        ]
        result = self.policy.evaluate_teams(teams)
        self.assertEqual(len(result.violations), 2)
        self.assertEqual(result.score, 0.5)

    def test_each_violation_names_its_own_team(self):
        teams = [make_team(name="A", size=4), make_team(name="B", size=2), make_team(name="C", size=6)]
        messages = [violation.message for violation in self.policy.evaluate_teams(teams).violations]
        self.assertEqual(len(messages), 2)
        self.assertIn("B", messages[0])
        self.assertIn("C", messages[1])

    def test_all_invalid_teams_score_zero(self):
        teams = [make_team(name="A", size=1), make_team(name="B", size=7), make_team(name="C", size=9)]
        result = self.policy.evaluate_teams(teams)
        self.assertEqual(result.score, 0.0)
        self.assertEqual(len(result.violations), 3)

    def test_empty_allocation_scores_one(self):
        result = self.policy.evaluate_teams([])
        self.assertEqual(result.score, 1.0)
        self.assertTrue(result.satisfied)

    def test_score_stays_between_zero_and_one(self):
        for sizes in ((4,), (1,), (4,1), (1,2,3), (0,0), ()):
            with self.subTest(sizes=sizes):
                teams = [make_team(F"Team {i}", size=size) for i, size in enumerate(sizes)]
                score = self.policy.evaluate_teams(teams).score
                self.assertTrue(0.0 <= score <= 1.0)

    def test_team_order_does_not_change_score(self):
        teams = [make_team(name="A", size=4), make_team(name="B", size=2), make_team(name="C", size=5)]
        teams_normal_evaluation = self.policy.evaluate_teams(teams)
        teams_backward_evaluation = self.policy.evaluate_teams(list(reversed(teams)))
        self.assertEqual(teams_normal_evaluation.score, teams_backward_evaluation.score)
        self.assertEqual(len(teams_normal_evaluation.violations), len(teams_backward_evaluation.violations))


    