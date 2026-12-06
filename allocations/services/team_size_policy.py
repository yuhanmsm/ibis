from typing import override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class TeamSizePolicy(AllocationPolicy):
    def __init__(
        self, min_size: int = 4, max_size: int = 5, priority: int = 100, hard_condition: bool = True
    ):
        if min_size < 1 or max_size < min_size:
            raise ValueError("min_size must be between 1 and max_size.")

        super().__init__("Team size policy", priority, hard_condition)
        self.min_size: int = min_size
        self.max_size: int = max_size


    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        violations = [ 
            evaluation.violations[0] for team in teams if (evaluation := self._evaluate_team(team))
        ]
        score = 1 if not teams else 1 - (len(violations) / len(teams))
        return PolicyEvaluation(score, violations)

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        number_of_members = len(team.members)
        if number_of_members < self.min_size or number_of_members > self.max_size:
            return PolicyEvaluation(0, [PolicyViolation(
                    f"{team.name} has {number_of_members} members. Member size should be {self.min_size} to {self.max_size}."
            )])
        return None
