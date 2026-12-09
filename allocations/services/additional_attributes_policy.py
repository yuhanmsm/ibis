from collections import Counter
from typing import ClassVar, override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)


class AdditionalAttributesPolicy(AllocationPolicy):
    """Members of a team should share the same value of one fixed attribute.

    Missing values (None or 0, the CSV code for "not provided") are ignored.
    A team with fewer than two valued members cannot be compared, so it is
    not evaluated. An evaluated team scores the share of its valued members who
    hold the most common value, so 3 matching out of 4 scores 0.75.

    :param attribute: The student attribute to match on, one of
    SUPPORTED_ATTRIBUTES
    :param priority: The priority that this policy should have
    :param hard_condition: Whether the policy must be satisfied fully
    :raises ValueError: If the attribute is not supported
    """
    SUPPORTED_ATTRIBUTES: ClassVar[tuple[str, ...]] = ("ambition", "schedule")

    def __init__(
        self, attribute: str, priority: int = 10, hard_condition: bool = False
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
        """Evaluate one team for how similar the members' attributes are,
        or return None if it cannot be evaluated."""
        values = [
            value
            for member in team.members
            if (value := getattr(member, self.attribute)) not in (None, 0)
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
        """Average the evaluated teams' scores, ignoring unevaluated teams."""
        results = [
            result
            for team in teams
            if (result := self._evaluate_team(team)) is not None
        ]
        if not results:
            return PolicyEvaluation(1.0, [])
        score = sum(evaluation.score for evaluation in results) / len(results)
        violations = [
            violation
            for evaluation in results
            if evaluation.violations
            for violation in evaluation.violations
        ]
        return PolicyEvaluation(score, violations)

