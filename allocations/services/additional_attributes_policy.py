from collections import Counter
from typing import ClassVar, override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class AdditionalAttributesPolicy(AllocationPolicy):
    SUPPORTED_ATTRIBUTES: ClassVar[tuple[str, ...]] = ("ambition", "schedule")

    def __init__(
        self, attribute: str, priority: int = 10, hard_condition=False
    ):
        if attribute not in self.SUPPORTED_ATTRIBUTES:
            raise ValueError(
                f"Unsupported attribute '{attribute}'. "
                f"Choose from: {', '.join(self.SUPPORTED_ATTRIBUTES)}."
            )
        super().__init__(f"Same {attribute}", priority, hard_condition)
        self.attribute = attribute

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        if team is None or len(team.members) == 0:
            return PolicyEvaluation(1.0, [])

        values = [
            getattr(member, self.attribute)
            for member in team.members
            if getattr(member, self.attribute) is not None
        ]

        if len(values) < 2:
            return None

        counts = Counter(values)
        if len(counts) == 1:
            return PolicyEvaluation(1.0, [])

        score = counts.most_common(1)[0][1] / len(values)
        breakdown = ", ".join(
            f"{value} ({number})" for value, number in counts.most_common()
        )
        violation = [
            PolicyViolation(
                f"{team.name} mixes {len(counts)} values of '{self.attribute}': {breakdown}."
            )
        ]
        return PolicyEvaluation(score, violation)

    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        results = [
            result
            for team in teams
            if (result := self._evaluate_team(team)) is not None
        ]
        if not results:
            return PolicyEvaluation(1.0)
        score = sum(evaluation.score for evaluation in results) / len(results)
        violations = [
            violation
            for evaluation in results
            if evaluation.violations
            for violation in evaluation.violations
        ]
        return PolicyEvaluation(score, violations)

