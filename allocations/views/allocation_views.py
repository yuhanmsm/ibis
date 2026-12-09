"""Views for generating team allocations."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from allocations.models import AllocationRun, Project
from allocations.services.allocation_runs import run_allocation


@login_required
@require_POST
def generate_allocation_view(request, project_id):
    """Generate a team allocation for one of the user's projects.

    Only POST is allowed, because generating changes data. Every attempt is
    saved as a run, and the outcome is reported to the user.
    """
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    if not project.students.exists():
        messages.error(request, f"{project.name} has no students to allocate.")
        return redirect("dashboard")

    run = run_allocation(project)

    if run.status == AllocationRun.Status.SUCCESS:
        messages.success(request, f"{project.name}: {run.message}")
    elif run.status == AllocationRun.Status.NOT_FOUND:
        messages.warning(request, f"{project.name}: {run.message}")
    else:
        messages.error(request, f"{project.name}: {run.message}")
    # TODO: redirect to the run's results page once it exists
    return redirect("dashboard")