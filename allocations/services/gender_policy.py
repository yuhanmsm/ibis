from collections import Counter
from typing import ClassVar, override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class GenderRepresentationPolicy(AllocationPolicy):
    GENDER_IDENTITES: ClassVar[dict[int, str]] = {
        0: "unspecified",
        1: "female",
        2: "male",
        3: "other/non-binary",
    }

    def __init__(self, priority: int, hard_condition: bool = False):
        super().__init__("Gender representation policy", priority, hard_condition)

    def _sole_member(self, team: TeamData):
        gender_counts = Counter(
            member.gender for member in team.members if member.gender != 0
        )
        return [
            PolicyViolation(
                f"{team.name} has only one {self.GENDER_IDENTITES.get(gender)} student."
            )
            for gender, count in gender_counts.items()
            if count == 1
        ]

    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        if not teams: return PolicyEvaluation(1.0)
        evaluations = [self._evaluate_team(team) for team in teams]
        score = sum(evaluation.score for evaluation in evaluations) / len(evaluations)
        violations = [
            violation for evaluation in evaluations for violation in evaluation.violations
        ]
        return PolicyEvaluation(score, violations)

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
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
