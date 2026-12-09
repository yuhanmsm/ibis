from typing import override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class AttainmentPolicy(AllocationPolicy):
    """Teams should contain students with similar prior marks (c-scores).

    A team's spread is its highest c-score minus its lowest. A spread above
    max_spread is one violation. Students with no c-score (None) are ignored,
    and a team with fewer than two scored students has no spread to measure,
    so it is not evaluated and scores 1.0.

    The score is graded, not pass/fail: a evaluated team scores 1 - spread/100,
    so a tighter team scores higher even when it is within max_spread. C-scores
    run from 0 to 100, so the score stays between 0 and 1. The policy score is
    the average of the team scores over all teams, with unevaluated teams counted
    as 1.0, and 1.0 if there are no teams.

    :param max_spread: The largest allowed gap between the highest and lowest
    c-score in a team, in c-score points (0 to 100)
    :param priority: The priority that this policy should have
    :param hard_condition: Whether the policy must be satisfied fully
    :raises ValueError: If max_spread is not between 0 and 100
    """

    def __init__(self, max_spread: int, priority: int = 50, hard_condition: bool = False):
        if not 0 <= max_spread <= 100:
            raise ValueError("max_spread must be between 0 and 100.")
        super().__init__("Attainment policy", priority, hard_condition)
        self.max_spread: int = max_spread

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        """Evaluate the c-score spread of one team."""
        scores = [
            student.c_score for student in team.members if student.c_score is not None
        ]

        # Teams with 1 or no members have zero attainment spread by default
        if len(scores) < 2:
            return PolicyEvaluation(1.0)

        lowest_score = min(scores)
        highest_score = max(scores)
        score_spread = highest_score - lowest_score

        violations: list[PolicyViolation] = []

        if score_spread > self.max_spread:
            violations.append(
                PolicyViolation(
                    f"{team.name} has a c-score spread of {score_spread} "
                    + f", exceeding the maximum of {self.max_spread}."
                )
            )
        return PolicyEvaluation(score=(1 - (score_spread / 100)), violations=violations)

    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        """Average the team scores, counting teams that are not evaluated as 1.0."""
        if not teams:
            return PolicyEvaluation(1)

        team_evaluations = [self._evaluate_team(team) for team in teams]
        average_score = sum(evaluation.score for evaluation in team_evaluations) / len(
            team_evaluations
        )
        violations = [
            violation
            for evaluation in team_evaluations
            for violation in evaluation.violations
        ]

        return PolicyEvaluation(score=average_score, violations=violations)
