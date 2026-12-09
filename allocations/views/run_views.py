"""Views for displaying allocation run results."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from allocations.models import AllocationRun, Project


@login_required
def run_detail(request, project_id, run_id):
    """Display the results of a particular allocation run."""

    # Only the project owner can view the results.
    project = get_object_or_404(
        Project,
        id=project_id,
        owner=request.user,
    )

    # Make sure this run belongs to the selected project.
    run = get_object_or_404(
        AllocationRun,
        id=run_id,
        project=project,
    )

    outcomes = run.outcomes or []

    # Check whether any soft policy was not satisfied.
    has_soft_violations = any(
        not outcome["hard"] and not outcome["satisfied"]
        for outcome in outcomes
    )

    # Decide which banner should be displayed.
    if run.status == AllocationRun.Status.SUCCESS:

        if has_soft_violations:
            banner_type = "warning"
        else:
            banner_type = "success"

    else:
        banner_type = "danger"

    # Use the saved snapshot, not the project's current teams.
    teams = run.teams_snapshot or []

    context = {
        "project": project,
        "run": run,
        "outcomes": outcomes,
        "teams": teams,
        "banner_type": banner_type,
    }

    return render(
        request,
        "run_detail.html",
        context,
    )
