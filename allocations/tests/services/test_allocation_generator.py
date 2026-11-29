import random

from django.test import SimpleTestCase

from allocations.services.allocation_data import TeamData
from allocations.services.allocation_generator import (
    Evaluation,
    evaluate,
    is_better,
    make_initial_teams,
    plan_team_sizes,
)
from allocations.services.policies import AllocationPolicy, PolicyEvaluation, PolicyViolation
from allocations.services.team_size_policy import TeamSizePolicy
from allocations.tests.helpers import make_student
class PlanTeamSizesTestCase(SimpleTestCase):
    """Tests of plan_team_sizes()."""

    def test_mixed_sizes_when_not_exactly_divisible(self):
        """23 students in teams of 4-5 should give three 5s and two 4s."""
        sizes = plan_team_sizes(23, 4, 5)
        self.assertEqual(sizes, [5, 5, 5, 4, 4])

    def test_20_students(self):
        """20 students in teams of 4-5 should give the fewest teams: four teams of 5."""
        sizes = plan_team_sizes(20, 4, 5)
        self.assertEqual(sizes, [5, 5, 5, 5])

    def test_7_students_impossible(self):
        """7 students cannot form teams of 4-5."""
        sizes = plan_team_sizes(7, 4, 5)
        self.assertIsNone(sizes)


    def test_12_students(self):
        """12 students should give three teams of 4."""
        sizes = plan_team_sizes(12, 4, 5)
        self.assertEqual(sizes, [4, 4, 4])


    def test_300_students(self):
       """300 students should give sixty teams of 5."""
       sizes = plan_team_sizes(300, 4, 5)
       self.assertEqual(sizes, [5] * 60)

class MakeInitialTeamsTestCase(SimpleTestCase):
    """Tests of make_initial_teams()."""

    def setUp(self):
        """Runs before every test: 23 students and the sizes from plan_team_sizes."""
        self.students = [make_student(email=f"s{i}@example.org") for i in range(23)]
        self.sizes = [5, 5, 5, 4, 4]

    def emails_in(self, teams):
        """Helper: a list of every member's email across all teams."""
        return [student.email for team in teams for student in team.members]

    def test_team_sizes_match_planned_sizes(self):
        """Each team should have exactly the planned number of members."""
        teams = make_initial_teams(self.students, self.sizes, random.Random(1))
        self.assertEqual([len(team.members) for team in teams], self.sizes)

    def test_every_student_allocated_exactly_once(self):
        """All 23 students appear, and nobody appears twice."""
        teams = make_initial_teams(self.students, self.sizes, random.Random(1))
        emails = self.emails_in(teams)
        self.assertEqual(len(emails), 23)
        self.assertEqual(len(set(emails)), 23)
        self.assertEqual(set(emails), {s.email for s in self.students})

    def test_original_student_list_is_not_changed(self):
        """Shuffling must happen on a copy, not the caller's list."""
        original = list(self.students)
        make_initial_teams(self.students, self.sizes, random.Random(1))
        self.assertEqual(self.students, original)

    def test_same_seed_gives_same_teams(self):
        """The same seed should give identical teams, so runs are repeatable."""
        teams_a = make_initial_teams(self.students, self.sizes, random.Random(42))
        teams_b = make_initial_teams(self.students, self.sizes, random.Random(42))
        self.assertEqual(self.emails_in(teams_a), self.emails_in(teams_b))

    def test_teams_are_named_in_order(self):
        """Teams should be called Team 1, Team 2, ..."""
        teams = make_initial_teams(self.students, self.sizes, random.Random(1))
        self.assertEqual([team.name for team in teams],
                         ["Team 1", "Team 2", "Team 3", "Team 4", "Team 5"])

class FixedScorePolicy(AllocationPolicy):
    """Fake policy for tests: always returns the score and violations it was given."""

    def __init__(self, score, priority=50, hard_condition=False, broken=False):
        super().__init__("Fixed score policy", priority, hard_condition)
        self.score = score
        self.broken = broken

    def evaluate_teams(self, teams):
        violations = [PolicyViolation("Fake violation")] if self.broken else []
        return PolicyEvaluation(self.score, violations)


class EvaluateTestCase(SimpleTestCase):
    """Tests of evaluate()."""

    def setUp(self):
        students = [make_student(email=f"s{i}@example.org") for i in range(6)]
        self.team_of_6 = [TeamData("Team 1", students)]

    def test_weighted_soft_score(self):
        """0.9 at priority 80 and 0.6 at priority 20 should give 0.84."""
        policies = [FixedScorePolicy(0.9, priority=80), FixedScorePolicy(0.6, priority=20)]
        result = evaluate(self.team_of_6, policies)
        self.assertAlmostEqual(result.soft_score, 0.84)

    def test_no_soft_policies_gives_perfect_soft_score(self):
        """With no preferences there is nothing to break, so soft_score is 1.0."""
        result = evaluate(self.team_of_6, [])
        self.assertEqual(result.soft_score, 1.0)
        self.assertEqual(result.hard_violations, 0)

    def test_broken_hard_policy_is_counted(self):
        """A team of 6 breaks a hard 4-5 team size rule."""
        policies = [TeamSizePolicy(4, 5, priority=100, hard_condition=True)]
        result = evaluate(self.team_of_6, policies)
        self.assertEqual(result.hard_violations, 1)

    def test_satisfied_hard_policy_is_not_counted(self):
        """A team of 6 satisfies a hard 5-6 team size rule."""
        policies = [TeamSizePolicy(5, 6, priority=100, hard_condition=True)]
        result = evaluate(self.team_of_6, policies)
        self.assertEqual(result.hard_violations, 0)

    def test_hard_policies_do_not_affect_soft_score(self):
        """A broken hard policy with score 0 must not drag the soft score down."""
        policies = [
            FixedScorePolicy(0.0, priority=100, hard_condition=True, broken=True),
            FixedScorePolicy(0.8, priority=50),
        ]
        result = evaluate(self.team_of_6, policies)
        self.assertEqual(result.hard_violations, 1)
        self.assertAlmostEqual(result.soft_score, 0.8)

    def test_one_outcome_per_policy_in_order(self):
        """Every policy appears in outcomes, in the order given."""
        policies = [FixedScorePolicy(0.5), FixedScorePolicy(0.7)]
        result = evaluate(self.team_of_6, policies)
        self.assertEqual([o.policy for o in result.outcomes], policies)

class IsBetterTestCase(SimpleTestCase):
    """Tests of is_better()."""

    def make(self, hard, soft):
        """Helper: an Evaluation with the given numbers and no outcomes."""
        return Evaluation(hard_violations=hard, soft_score=soft, outcomes=[])

    def test_fewer_hard_violations_wins_even_with_lower_soft_score(self):
        self.assertTrue(is_better(self.make(0, 0.1), self.make(1, 0.99)))

    def test_more_hard_violations_loses(self):
        self.assertFalse(is_better(self.make(1, 0.99), self.make(0, 0.1)))

    def test_equal_hard_higher_soft_wins(self):
        self.assertTrue(is_better(self.make(0, 0.9), self.make(0, 0.8)))

    def test_equal_hard_lower_soft_loses(self):
        self.assertFalse(is_better(self.make(0, 0.8), self.make(0, 0.9)))

    def test_equal_nonzero_hard_compares_soft(self):
        """Both break 2 hard rules: soft score decides."""
        self.assertTrue(is_better(self.make(2, 0.7), self.make(2, 0.5)))

    def test_exact_tie_is_not_better(self):
        self.assertFalse(is_better(self.make(0, 0.8), self.make(0, 0.8)))