from django.test import TestCase

from allocations.services.gender_policy import GenderRepresentationPolicy
from allocations.tests.helpers import make_team

class GenderRepresentationPolicyTestCase(TestCase):
    def setUp(self):
        self.policy = GenderRepresentationPolicy()

    def test_homogeneous_teams_pass(self):
        for team_genders in ((0,0,0,0), (1,1,1,1), (2,2,2,2), (3,3,3,3)):
            with self.subTest(team_genders=team_genders):
                self.assertTrue(self.policy.evaluate_teams([make_team(genders=team_genders)]))

    def test_sole_woman_in_team(self):
        result = self.policy.evaluate_teams([make_team(genders=(1,2,2,2))])
        self.assertEqual(len(result.violations), 1)
        self.assertIn("female", result.violations[0].message)

    def test_sole_man_in_team(self):
        result = self.policy.evaluate_teams([make_team(genders=(2,1,1,1))])
        self.assertEqual(len(result.violations), 1)
        self.assertIn("male", result.violations[0].message)

    def test_two_women_or_men_is_fine(self):
        result = self.policy.evaluate_teams([make_team(genders=(2,2,1,1))])
        self.assertTrue(result.satisfied)

    def test_sole_undisclosed_is_not_flagged(self):
        result = self.policy.evaluate_teams([make_team(genders=(0,1,1,2,2))])
        self.assertTrue(result.satisfied)

    def test_undisclosed_never_causes_a_violation(self):
        for team_genders in ((0,0,0,0), (2,2,0,0), (1,1,1,0)):
            with self.subTest(team_genders=team_genders):
                self.assertTrue(self.policy.evaluate_teams([make_team(genders=team_genders)]))

    def test_undisclosed_does_not_pair_up_a_sole_member(self):
        result = self.policy.evaluate_teams([make_team(genders=(2,0,0,0))])
        self.assertEqual(len(result.violations), 1)

    def test_sole_other_is_flagged(self):
        result = self.policy.evaluate_teams([make_team(genders=(3,1,1,1))])
        self.assertEqual(len(result.violations), 1)

    def test_score_stays_between_zero_and_one(self):
        for team_genders in ((2,), (2,1), (2,1,3), (0,0), ()):
            with self.subTest(team_genders=team_genders):
                score = self.policy.evaluate_teams([make_team(genders=team_genders)]).score
                self.assertTrue(0.0 <= score <= 1.0)

    def test_two_sole_members_in_one_team_give_two_violations(self):
        result = self.policy.evaluate_teams([make_team(genders=(1,2,3))])
        self.assertEqual(len(result.violations), 3)

    def test_does_not_mutate_the_teams(self):
        team = make_team(genders=(2,1,1))
        team_before = list(team.members)
        self.policy.evaluate_teams([team])
        self.assertEqual(team.members, team_before)

    def test_homogeneous_teams_satisfied_for_every_category(self):
        for category, number in (("female", 1), ("male", 2), ("other", 3), ("undisclosed", 0)):
            with self.subTest(category=category):
                result = self.policy.evaluate_teams([make_team(genders=(number,) * 4)])
                self.assertTrue(result.satisfied)
                self.assertEqual(result.score, 1.0)

    def test_empty_allocation_scores_one(self):
        result = self.policy.evaluate_teams([])
        self.assertEqual(result.score, 1.0)
        self.assertTrue(result.satisfied)

    def test_team_order_does_not_change_score(self):
        teams = [
            make_team(name="A", genders=(1,2,2,2)),
            make_team(name="B", genders=(1,3)),
            make_team(name="C", genders=(1,1,2,2)),
        ]
        teams_evaluation = self.policy.evaluate_teams(teams)
        teams_backwards_evaluation = self.policy.evaluate_teams(list(reversed(teams)))
        self.assertAlmostEqual(teams_evaluation.score, teams_backwards_evaluation.score)
        self.assertEqual(len(teams_evaluation.violations), len(teams_backwards_evaluation.violations))
