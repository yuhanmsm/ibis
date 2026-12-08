"""Views for a user's projects: the menu of projects, and creating a project
from uploaded CSV files."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count
from django.shortcuts import redirect, render

from allocations.forms import ProjectCreateForm
from allocations.models import Project
from allocations.services.csv_import import CohortImport, read_cohort, save_cohort


@login_required
def dashboard(request):
    """Show the page users see after logging in: a menu of their own projects.

    Projects are listed newest first, each with its number of students and
    whether it has been allocated to teams yet.
    """
    projects = request.user.projects.annotate(
        # distinct, as counting both students and teams joins both tables
        student_count=Count("students", distinct=True),
        team_count=Count("teams", distinct=True),
    ).order_by("-created_at", "-id")
    return render(request, "dashboard.html", {"projects": projects})


@login_required
def project_create(request):
    """Create a project from its cohort files, or show what is wrong with them.

    Nothing is saved unless every student in the files is valid. A valid upload
    creates the project, owned by the logged in user, and leads on to its
    allocation policies.
    """
    problems = ()
    if request.method == "POST":
        form = ProjectCreateForm(request.POST, request.FILES)
        if form.is_valid():
            cohort = read_cohort(
                form.cleaned_data["student_file"], form.cleaned_data["marks_file"]
            )
            if cohort.is_valid:
                project = _save_project(form, request.user, cohort)
                _report_import(request, project, cohort)
                return redirect("policies", project_id=project.id)
            problems = cohort.problems
    else:
        form = ProjectCreateForm()
    return render(
        request,
        "project_create.html",
        {
            "form": form,
            "problems": problems,
            # Problems only name their file when two files were uploaded
            "show_file_column": any(problem.file for problem in problems),
        },
    )


def _save_project(form, owner, cohort: CohortImport) -> Project:
    # Save the project and its students together, so neither exists without the other
    with transaction.atomic():
        project = form.save(commit=False)
        project.owner = owner
        project.save()
        save_cohort(project, cohort.students)
    return project


def _report_import(request, project: Project, cohort: CohortImport) -> None:
    # Tell the user how many students were imported
    count = len(cohort.students)
    students = "student" if count == 1 else "students"
    messages.success(request, f"{count} {students} imported into {project.name}.")
    for notice in cohort.notices:
        messages.warning(request, notice)