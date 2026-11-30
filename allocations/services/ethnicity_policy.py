from collections import Counter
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

    def __init__(self, min_categories: int, priority: int, hard_condition: bool = False):
        if min_categories < 2:
            raise ValueError("min_categories must be at least 2.")
        super().__init__("Ethinicity diversity policy", priority, hard_condition)
        self.min_categories = min_categories

    def _check_diversity(self, team: TeamData) -> tuple[float, PolicyViolation | None] | None:
        disclosed_ethnicities = [member.ethnicity for member in team.members if member.ethnicity != 0]
        if len(disclosed_ethnicities) < 2:
            return None
        min_ethnicities_required = min(self.min_categories, len(disclosed_ethnicities))
        num_distinct_ethnicities = len(Counter(disclosed_ethnicities))
        if num_distinct_ethnicities >= min_ethnicities_required:
            return 1.0, None
        return num_distinct_ethnicities/min_ethnicities_required, PolicyViolation(
            f"{team.name} has {num_distinct_ethnicities} disclosed ethnicities among {len(disclosed_ethnicities)} disclosed students (wanted at least {min_ethnicities_required})."
        )

    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        results = [result for team in teams if (result := self._check_diversity(team)) is not None]
        if not results: return PolicyEvaluation(1.0)
        overall_score = sum(score for score, _ in results) / len(results)
        return PolicyEvaluation(overall_score, [violation for _, violation in results if violation])

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        return super()._evaluate_team(team)
