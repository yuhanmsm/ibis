from typing import override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class TeamSizePolicy(AllocationPolicy):
    """Every team must have between min_size and max_size members, inclusive.

    A team outside the limits is one violation. A team scores 1.0 if it is
    within the limits and 0.0 if not, and the policy scores the share of
    teams that are within them. Empty allocations score 1.0. This policy is
    a hard condition by default, so an allocation that breaks it is not
    returned as valid.

    :param min_size: The smallest allowed team size, at least 1
    :param max_size: The largest allowed team size, at least min_size
    :param priority: The priority that this policy should have
    :param hard_condition: Whether the policy must be satisfied fully
    :raises ValueError: If the limits are not 1 <= min_size <= max_size
    """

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
        """Average the team scores, counting teams with no disclosed gender as 1.0."""
        violations = [ 
            evaluation.violations[0] for team in teams if (evaluation := self._evaluate_team(team))
        ]
        score = 1 if not teams else 1 - (len(violations) / len(teams))
        return PolicyEvaluation(score, violations)

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        """Return an evaluation with a violation and no score if the team is outside the limits, else None."""
        number_of_members = len(team.members)
        if number_of_members < self.min_size or number_of_members > self.max_size:
            return PolicyEvaluation(0, [PolicyViolation(
                    f"{team.name} has {number_of_members} members. Member size should be {self.min_size} to {self.max_size}."
            )])
        return None
