from collections import Counter
from typing import ClassVar, override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class EthnicityDiversityPolicy(AllocationPolicy):
    """Teams should not consist of a single disclosed ethnic group.

    Ethnicity 0 (not provided) is never counted as a group. A team needs at
    least min(min_categories, d) distinct groups, where d is its number of
    disclosed students, so the requirement never exceeds what the team could
    contain. A team with fewer than two disclosed students is not evaluated.
    A evaluated team that meets the requirement scores 1.0, and one that does
    not scores distinct/required and has one violation. The policy score is
    the average over evaluated teams, and 1.0 if none were evaluated.

    Sole-member and cohort-distribution interpretations of "diversity" were
    considered and rejected: sole-member pushes minority students into
    separate teams, and distribution matching needs cohort-wide context.

    :param min_categories: The number of distinct groups a evaluated team should
    contain, at least 2
    :param priority: The priority that this policy should have
    :param hard_condition: Whether the policy must be satisfied fully
    :raises ValueError: If min_categories is less than 2
    """

    ETHNICITIES: ClassVar[dict[int, str]] = {
        0: "Unspecified",
        1: "Asian, or Asian British",
        2: "Black, Black British, Carribean, or African",
        3: "Mixed, or multiple ethnic groups",
        4: "White",
        5: "Other ethnic group (e.g. Arab)"
    }

    def __init__(self, min_categories: int = 2, priority: int = 30, hard_condition: bool = False):
        if min_categories < 2:
            raise ValueError("min_categories must be at least 2.")
        super().__init__("Ethnicity diversity policy", priority, hard_condition)
        self.min_categories = min_categories

    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        """Average the evaluated teams' scores, leaving out teams with fewer than two disclosed students."""
        results = [result for team in teams if (result := self._evaluate_team(team)) is not None]
        if not results: return PolicyEvaluation(1.0)
        overall_score = sum(evaluation.score for evaluation in results) / len(results)
        violations = [violation for evaluation in results if evaluation.violations for violation in evaluation.violations]
        return PolicyEvaluation(overall_score, violations)

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        """Return (score, violation) for a team, or None if it is not evaluated."""
        disclosed_ethnicities = [member.ethnicity for member in team.members if member.ethnicity != 0]
        if len(disclosed_ethnicities) < 2:
            return None
        min_ethnicities_required = min(self.min_categories, len(disclosed_ethnicities))
        num_distinct_ethnicities = len(Counter(disclosed_ethnicities))
        if num_distinct_ethnicities >= min_ethnicities_required:
            return PolicyEvaluation(1.0, [])
        return PolicyEvaluation(num_distinct_ethnicities/min_ethnicities_required, [PolicyViolation(
            f"{team.name} has {num_distinct_ethnicities} disclosed ethnicities among {len(disclosed_ethnicities)} disclosed students (wanted at least {min_ethnicities_required})."
        )])
