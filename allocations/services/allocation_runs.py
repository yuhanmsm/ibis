

from django.db import transaction
from django.forms.models import model_to_dict

from allocations.models import AllocationRun, Project, ProjectPolicyConfig, Student, Team
from allocations.services.allocation_data import StudentData
from allocations.services.allocation_generator import (
    DEFAULT_TIME_LIMIT,
    AllocationResult,
    generate_allocation,
)


def student_to_data(student: Student) -> StudentData:
    """Convert a saved Student into the StudentData the generator works with."""
    return StudentData(
        first_name=student.first_name,
        last_name=student.last_name,
        email=student.email,
        gender=student.gender,
        ethnicity=student.ethnicity,
        c_score=student.c_score,
        ambition=student.ambition,
        schedule=student.schedule,
    )


def policy_snapshot(config: ProjectPolicyConfig) -> dict:
    """A copy of the policy settings, stored with the run so it stays
    interpretable after the settings are changed."""
    return model_to_dict(config, exclude=["id", "project"])


def outcomes_to_json(result: AllocationResult) -> list[dict]:
    """One plain dictionary per policy, ready to store and show on the results page."""
    return [
        {
            "name": outcome.policy.name,
            "hard": outcome.policy.hard_condition,
            "priority": outcome.policy.priority,
            "score": round(outcome.evaluation.score, 4),
            "satisfied": outcome.evaluation.satisfied,
            "violations": [violation.message for violation in outcome.evaluation.violations],
        }
        for outcome in result.outcomes
    ]


def teams_to_json(result: AllocationResult) -> list[dict]:
   
    return [
        {"name": team.name, "members": [member.email for member in team.members]}
        for team in result.teams
    ]


def run_allocation(
    project: Project, time_limit: float | None = None, seed: int | None = None
) -> AllocationRun:
    """Allocate a project's students to teams and save the attempt as a run."""
    if time_limit is None:
        time_limit = DEFAULT_TIME_LIMIT
    config, _ = ProjectPolicyConfig.objects.get_or_create(project=project)
    snapshot = policy_snapshot(config)
    students = [student_to_data(student) for student in project.students.order_by("id")]

   
    try:
        result = generate_allocation(
            students, config.to_allocation_policies(), time_limit=time_limit, seed=seed
        )
    except ValueError as error:
      
        return AllocationRun.objects.create(
            project=project,
            status=AllocationRun.Status.INFEASIBLE,
            message=f"The allocation policy cannot be used: {error}",
            policy_snapshot=snapshot,
        )

    return _save_run(project, result, snapshot)


def _save_run(project: Project, result: AllocationResult, snapshot: dict) -> AllocationRun:
    
    with transaction.atomic():
        run = AllocationRun.objects.create(
            project=project,
            status=AllocationRun.Status(result.status.value),
            message=result.message,
            soft_score=result.soft_score,
            time_taken=result.time_taken,
            policy_snapshot=snapshot,
            outcomes=outcomes_to_json(result),
            teams_snapshot=teams_to_json(result),
        )
        if result.is_valid:
            project.teams.all().delete()   # students' team links become empty
            for team_data in result.teams:
                team = Team.objects.create(project=project, name=team_data.name)
                emails = [member.email for member in team_data.members]
                project.students.filter(email__in=emails).update(team=team)
    return run