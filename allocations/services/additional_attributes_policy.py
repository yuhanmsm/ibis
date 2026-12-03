from collections import Counter
from typing import ClassVar, override

from allocations.services.allocation_data import TeamData
from allocations.services.policies import (
    AllocationPolicy,
    PolicyEvaluation,
    PolicyViolation,
)

class AdditionalAttributesPolicy(AllocationPolicy):

    def __init__(self, name: str, attribute: str, priority: int = 5, hard_condition = False):
        if not attribute.strip():
            raise ValueError("attribute must be a non-empty column name.")
        super().__init__(name, priority, hard_condition)
        self.attribute = attribute

    def _values(self, team: TeamData) -> list[str]:
        raw_values = (member.get_attribute(self.attribute) for member in team.members)
        return [value.strip().lower() for value in raw_values if value and value.strip()]

    @override
    def _evaluate_team(self, team: TeamData) -> PolicyEvaluation:
        ambitions = [member.ambition for member in team.members]
        schedules = [member.schedule for member in team.members]

        ambitions_count = Counter(ambitions)
        schedules_count = Counter(schedules)

        ambitions_score = ambitions_count.most_common(1)[0][1] / len(team.members)
        schedules_score = schedules_count.most_common(1)[0][1] / len(team.members)

        if len(ambitions) < 2 and len(schedules) < 2:
            return None
        if len(ambitions_count) == 1 and len(schedules_count) == 1:
            return PolicyEvaluation(1.0, None)

        score = (ambitions_score + schedules_score) / 2
        breakdown = ", ".join([f"{value} ({name})" for value, name in ambitions_count.most_common()] 
                              + [f"{value} ({name})" for value, name in schedules_count.most_common()])
        violation = [PolicyViolation(f"{team.name} mixes {len(ambitions_count) + len(schedules_count)} values of 'ambition' and 'schedule': {breakdown}.")]
        return PolicyEvaluation(score, violation)

    @override
    def evaluate_teams(self, teams: list[TeamData]) -> PolicyEvaluation:
        results = [result for team in teams if (result := self._evaluate_team(team)) is not None]
        if not results:
            return PolicyEvaluation(1.0)
        score = sum(evaluation.score for evaluation in results) / len(results)
        violations = [violation for evaluation in results if evaluation.violations for violation in evaluation.violations]
        return PolicyEvaluation(score, violations)

    