from django.test import TestCase

from allocations.services.additional_attributes_policy import AdditionalAttributesPolicy
from allocations.tests.helpers import make_team

# ambition: 1: exceed, 2: meet, 3: reduce, 0: not provided
EXCEED, MEET, REDUCE = 1, 2, 3
# schedule: 1: yes, 2: no, 0: not provided
YES, NO = 1, 2

class AdditionalAttributesPolicyTestCase(TestCase):
    def setUp(self):
        self.policy = AdditionalAttributesPolicy("ambition")

    # --- test __init__ constructor ---

    def test_is_soft_condition_by_default(self):
        self.assertFalse(AdditionalAttributesPolicy("ambition").hard_condition)

    def test_hard_condition_can_be_overriden(self):
        policy = AdditionalAttributesPolicy("ambition", hard_condition=True)
        self.assertTrue(policy.hard_condition)

    def test_priority_is_stored(self):
        self.assertEqual(AdditionalAttributesPolicy("ambition", priority=70).priority, 70)

    def test_negative_priority_is_rejected(self):
        with self.assertRaises(ValueError):
            AdditionalAttributesPolicy("ambition", priority=-1)

    def test_supported_attributes_are_accepted(self):
        for attribute in ("ambition", "schedule"):
            with self.subTest(attribute=attribute):
                self.assertEqual(AdditionalAttributesPolicy(attribute).attribute, attribute)

    def test_unsupported_attributes_are_rejected(self):
        for attribute in ("favourite_colour", "", "  ", "gender", "c_score", "Ambition"):
            with self.subTest(attribute=attribute):
                with self.assertRaises(ValueError):
                    AdditionalAttributesPolicy(attribute)


    # --- test _evaluate_team() and evaluate_teams() ---

    def test_uniform_teams_satisfied(self):
        for value in (EXCEED, MEET, REDUCE):
            with self.subTest(value=value):
                result = self.policy.evaluate_teams([make_team(ambitions=(value,) * 4)])
                self.assertTrue(result.satisfied)
                self.assertEqual(result.score, 1.0)

    def test_mixed_team_has_one_violation(self):
        result = self.policy.evaluate_teams([
            make_team(ambitions=(EXCEED, EXCEED, EXCEED, MEET))
        ])
        self.assertEqual(len(result.violations), 1)
        self.assertFalse(result.satisfied)

    def test_exact_scores(self):
        cases = [
            ((EXCEED, EXCEED, EXCEED, MEET), 0.75),
            ((EXCEED, EXCEED, MEET, MEET), 0.5),
            ((EXCEED, EXCEED, EXCEED, EXCEED, MEET), 0.8),
            ((EXCEED, MEET), 0.5),
            ((MEET, MEET, MEET, MEET), 1.0),
            ((EXCEED, MEET, REDUCE), 1 / 3)
        ]
        for students_ambitions, expected_scores in cases:
            with self.subTest(students_ambitions=students_ambitions):
                score = self.policy.evaluate_teams([make_team(ambitions=students_ambitions)]).score
                self.assertAlmostEqual(score, expected_scores)

    def test_three_distinct_values_are_one_violation(self):
        result = self.policy.evaluate_teams([make_team(ambitions=(EXCEED, MEET, REDUCE))])
        self.assertEqual(len(result.violations), 1)
        self.assertIn("3", result.violations[0].message)

    def test_score_stays_between_zero_and_one(self):
        cases = ((), (EXCEED,), (EXCEED, MEET), (EXCEED, MEET, REDUCE), (MEET,)*5, (0, 0), (EXCEED, 0, MEET))
        for ambitions in cases:
            with self.subTest(ambitions=ambitions):
                score = self.policy.evaluate_teams([make_team(ambitions=ambitions)]).score
                self.assertTrue(0.0 <= score <= 1.0)

    def test_violation_names_team_attribute_and_counts(self):
        message = self.policy.evaluate_teams([
            make_team("Team Test", ambitions=(EXCEED, EXCEED, EXCEED, MEET))
        ]).violations[0].message
        self.assertIn("Team Test", message)
        self.assertIn("ambition", message)
        self.assertNotIn("schedule", message)
        self.assertIn("1 (3)", message) # value 1 is held by 3 members
        self.assertIn("2 (1)", message) # value 2 is held by 1 member

    def test_schedule_message_names_schedule(self):
        policy = AdditionalAttributesPolicy("schedule")
        message = policy.evaluate_teams([
            make_team("Team Test", schedules=(YES, YES, YES, NO))
        ]).violations[0].message
        self.assertNotIn("ambition", message)
        self.assertIn("schedule", message)

    def test_missing_values_are_ignored(self):
        for ambitions in ((EXCEED, 0,0,0), (0,0,0,0), (0,)):
            with self.subTest(ambitions=ambitions):
                result = self.policy.evaluate_teams([make_team(ambitions=ambitions)])
                self.assertTrue(result.satisfied)
                self.assertEqual(result.score, 1.0)

    def test_missing_value_does_not_hide_a_real_mismatch(self):
        result = self.policy.evaluate_teams([
            make_team(ambitions=(EXCEED, MEET, 0, 0))
        ])
        self.assertEqual(len(result.violations), 1)
        self.assertAlmostEqual(result.score, 0.5)

    def test_missing_value_does_not_count_as_a_different_value(self):
        result = self.policy.evaluate_teams([make_team(ambitions=(MEET, MEET, MEET, 0))])
        self.assertTrue(result.satisfied)
        self.assertEqual(result.score, 1.0)

    def test_score_uses_valued_members_only(self):
        # 2 of 3 valued members match, so 2/3, not 2/5
        result = self.policy.evaluate_teams([make_team(ambitions=(EXCEED, EXCEED, MEET, 0, 0))])
        self.assertAlmostEqual(result.score, 2 / 3)

    def test_zero_is_treated_as_missing(self):
        # 0 is the CSV code for "not provided", so it is ignored like None
        result = self.policy.evaluate_teams([make_team(ambitions=(0, 0, EXCEED))])
        self.assertTrue(result.satisfied)      # only one valued member: not judged
        self.assertEqual(result.score, 1.0)

    def test_zero_does_not_count_as_a_different_value(self):
        result = self.policy.evaluate_teams([make_team(ambitions=(0, EXCEED, EXCEED))])
        self.assertTrue(result.satisfied)

    # --- team shapes ---

    def test_empty_team_does_not_crash(self):
        result = self.policy.evaluate_teams([make_team()])
        self.assertEqual(result.score, 1.0)
        self.assertTrue(result.satisfied)

    def test_single_member_team_is_not_judged(self):
        result = self.policy.evaluate_teams([make_team(ambitions=(EXCEED,))])
        self.assertTrue(result.satisfied)
        self.assertEqual(result.score, 1.0)

    def test_two_member_team_is_judged(self):
        self.assertTrue(
            self.policy.evaluate_teams([make_team(ambitions=(MEET, MEET))]).satisfied
        )
        self.assertFalse(
            self.policy.evaluate_teams([make_team(ambitions=(MEET, EXCEED))]).satisfied
        )

    # --- each policy judges only its own attribute ---

    def test_other_attribute_is_ignored(self):
        team = make_team(ambitions=(MEET,) * 4, schedules=(YES, YES, NO, NO))
        self.assertTrue(AdditionalAttributesPolicy("ambition").evaluate_teams([team]).satisfied)
        self.assertFalse(AdditionalAttributesPolicy("schedule").evaluate_teams([team]).satisfied)

    def test_unrelated_attributes_do_not_affect_the_result(self):
        team = make_team(
            ambitions=(EXCEED, EXCEED, MEET),
            genders=(1, 2, 3), ethnicities=(1, 2, 3), c_scores=(40, 60, 80),
        )
        self.assertEqual(len(self.policy.evaluate_teams([team]).violations), 1)

    def test_does_not_mutate_the_team(self):
        team = make_team(ambitions=(EXCEED, MEET, MEET))
        before = list(team.members)
        self.policy.evaluate_teams([team])
        self.assertEqual(team.members, before)


    def test_all_uniform_teams_are_satisfied(self):
        teams = [make_team("A", ambitions=(EXCEED,) * 4), make_team("B", ambitions=(MEET,) * 5)]
        result = self.policy.evaluate_teams(teams)
        self.assertTrue(result.satisfied)
        self.assertEqual(result.score, 1.0)

    def test_violation_count_matches_number_of_mixed_teams(self):
        teams = [
            make_team("A", ambitions=(MEET,) * 4),
            make_team("B", ambitions=(MEET, MEET, MEET, EXCEED)),
            make_team("C", ambitions=(EXCEED, MEET, REDUCE, MEET)),
            make_team("D", ambitions=(EXCEED,) * 4),
        ]
        self.assertEqual(len(self.policy.evaluate_teams(teams).violations), 2)

    def test_each_violation_names_its_own_team(self):
        teams = [
            make_team("A", ambitions=(MEET,) * 4),
            make_team("B", ambitions=(MEET, MEET, MEET, EXCEED)),
            make_team("C", ambitions=(EXCEED, EXCEED, MEET, MEET)),
        ]
        messages = [violation.message for violation in self.policy.evaluate_teams(teams).violations]
        self.assertEqual(len(messages), 2)
        self.assertIn("B", messages[0])
        self.assertIn("C", messages[1])

    def test_score_is_average_of_judged_teams(self):
        # A: 1.0, B: 0.75, C: 0.5 -> 0.75
        teams = [
            make_team("A", ambitions=(MEET,) * 4),
            make_team("B", ambitions=(MEET, MEET, MEET, EXCEED)),
            make_team("C", ambitions=(MEET, MEET, EXCEED, EXCEED)),
        ]
        self.assertAlmostEqual(self.policy.evaluate_teams(teams).score, 0.75)

    def test_unjudged_teams_are_left_out_of_the_average(self):
        # C has a single valued member, so only A and B count: (1.0 + 0.75) / 2
        teams = [
            make_team("A", ambitions=(MEET,) * 4),
            make_team("B", ambitions=(MEET, MEET, MEET, EXCEED)),
            make_team("C", ambitions=(EXCEED, 0, 0, 0)),
        ]
        result = self.policy.evaluate_teams(teams)
        self.assertAlmostEqual(result.score, 0.875)
        self.assertEqual(len(result.violations), 1)

    def test_no_judged_teams_scores_one(self):
        teams = [
            make_team("A", ambitions=(0, 0, 0)),
            make_team("B", ambitions=(EXCEED,)),
            make_team("C"),
        ]
        result = self.policy.evaluate_teams(teams)
        self.assertEqual(result.score, 1.0)
        self.assertTrue(result.satisfied)

    def test_empty_allocation_scores_one(self):
        result = self.policy.evaluate_teams([])
        self.assertEqual(result.score, 1.0)
        self.assertTrue(result.satisfied)

    def test_team_order_does_not_change_the_score(self):
        teams = [
            make_team("A", ambitions=(MEET,) * 4),
            make_team("B", ambitions=(MEET, MEET, MEET, EXCEED)),
            make_team("C", ambitions=(MEET, MEET, EXCEED, EXCEED)),
        ]
        forward = self.policy.evaluate_teams(teams)
        backward = self.policy.evaluate_teams(list(reversed(teams)))
        self.assertAlmostEqual(forward.score, backward.score)
        self.assertEqual(len(forward.violations), len(backward.violations))

    def test_schedule_policy_on_the_real_cohort_shape(self):
        # the sample file has only three students who answered No: the best
        # achievable team holds all three plus one Yes, scoring 0.75
        policy = AdditionalAttributesPolicy("schedule")
        result = policy.evaluate_teams([
            make_team("A", schedules=(NO, NO, NO, YES)),
            make_team("B", schedules=(YES,) * 5),
        ])
        self.assertEqual(len(result.violations), 1)
        self.assertAlmostEqual(result.score, (0.75 + 1.0) / 2)
