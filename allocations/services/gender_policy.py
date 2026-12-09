from collections import Counter
from typing import ClassVar, override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class GenderRepresentationPolicy(AllocationPolicy):
    """No student should be the only disclosed member of their gender in a team.

    Gender 0 (not provided) is ignored: it is never counted as a gender, so
    it cannot be a sole member and does not pair up a lone disclosed student.
    Each sole member is one violation. A team scores 1 - violations/disclosed,
    where disclosed is the number of students with a disclosed gender, and
    a team with nobody disclosed scores 1.0. The policy score is the average
    of the team scores.

    Limitation: a sole Other/Non-binary student is flagged like any other
    sole member, and the preference for a gender-diverse team when pairing
    is impossible is not implemented.

    :param priority: The priority that this policy should have
    :param hard_condition: Whether the policy must be satisfied fully
    """

    GENDER_IDENTITES: ClassVar[dict[int, str]] = {
        0: "unspecified",
        1: "female",
        2: "male",
        3: "other/non-binary",
    }

    def __init__(self, priority: int = 80, hard_condition: bool = False):
        super().__init__("Gender representation policy", priority, hard_condition)

    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        """Average the team scores, counting teams with no disclosed gender as 1.0."""
        if not teams: return PolicyEvaluation(1.0)
        evaluations = [self._evaluate_team(team) for team in teams]
        score = sum(evaluation.score for evaluation in evaluations) / len(evaluations)
        violations = [
            violation for evaluation in evaluations for violation in evaluation.violations
        ]
        return PolicyEvaluation(score, violations)

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        """Return one violation for each gender held by exactly one member in a team."""
        gender_counts = Counter(
            member.gender for member in team.members if member.gender != 0
        )

        number_of_disclosed = sum(gender_counts.values())
        violations = [
            PolicyViolation(
                    f"{team.name} has only one {self.GENDER_IDENTITES.get(gender)} student."
            )
            for gender, count in gender_counts.items()
            if count == 1
        ]
        
        score = 1.0 if number_of_disclosed == 0 else 1 - len(violations) / number_of_disclosed
        return PolicyEvaluation(score, violations)
