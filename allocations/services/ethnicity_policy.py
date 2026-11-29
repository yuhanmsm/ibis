from typing import ClassVar, override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class EthnicityDiversityPolicy(AllocationPolicy):
    ETHNICITIES: ClassVar[dict[int, str]] = {
        0: "Unspecified",
        1: "Asian, or Asian British",
        2: "Black, Black British, Carribean, or African",
        3: "Mixed, or multiple ethnic groups",
        4: "White",
        5: "Other ethnic group (e.g. Arab)"
    }

    def __init__(self, priority: int, hard_condition: bool = False):
        super().__init__("Ethinicity diversity policy", priority, hard_condition)


    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        return super().evaluate_teams(teams)

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        return super()._evaluate_team(team)
