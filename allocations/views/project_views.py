"""Views for a user's projects: the menu of projects, creating a project
from uploaded CSV files, exporting its allocation as a CSV file, and
deleting it."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import content_disposition_header
from django.utils.text import slugify

from allocations.forms import ProjectCreateForm
from allocations.models import Project
from allocations.services.csv_export import write_allocation_csv
from allocations.services.csv_import import CohortImport, read_cohort, save_cohort


@login_required
def dashboard(request):
    """Show the page users see after logging in: a menu of their own projects.

    Projects are listed newest first, each with its number of students and
    whether every student has been allocated to a team yet.
    """
    projects = request.user.projects.annotate(
        # distinct, as counting both students and teams joins both tables
        student_count=Count("students", distinct=True),
        team_count=Count("teams", distinct=True),
        unassigned_count=Count(
            "students", filter=Q(students__team=None), distinct=True
        ),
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


@login_required
def project_export(request, project_id):
    """Download the allocation of one of the user's projects as a CSV file.

    The file lists every student with their team, as in the sample output. A
    project can only be exported once every student is in a team; otherwise
    the user is sent back to the project's page with an error.
    """
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    if not _is_fully_allocated(project):
        messages.error(
            request,
            f"{project.name} can't be exported yet: every student must be in a team.",
        )
        return redirect("project_detail", project_id=project.id)
    response = HttpResponse(
        content_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": content_disposition_header(
                as_attachment=True, filename=_export_file_name(project)
            )
        },
    )
    write_allocation_csv(project, response)
    return response


@login_required
def project_delete(request, project_id):
    """Ask for confirmation, then delete one of the user's projects.

    Deleting a project also deletes its students, teams and policies.
    """
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    if request.method == "POST":
        project.delete()
        messages.success(request, f"{project.name} has been deleted.")
        return redirect("dashboard")
    return render(
        request,
        "project_confirm_delete.html",
        {"project": project, "student_count": project.students.count()},
    )


@login_required
def project_detail(request, project_id):
    """Show the students and allocation history of one project."""

    project = get_object_or_404(
        Project,
        id=project_id,
        owner=request.user,
    )

    students = project.students.all().order_by(
        "last_name",
        "first_name",
    )

    # AllocationRun has related_name="runs" on Project.
    runs = project.runs.all()

    context = {
        "project": project,
        "students": students,
        "runs": runs,
        "can_generate": students.exists(),
        # Same rule as the export itself, so the button never leads to a refusal
        "can_export": _is_fully_allocated(project),
    }

    return render(
        request,
        "project_detail.html",
        context,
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


def _is_fully_allocated(project: Project) -> bool:
    # A project can be exported once it has teams and no student is left out of them
    return project.teams.exists() and not project.students.filter(team=None).exists()


def _export_file_name(project: Project) -> str:
    # Name the file after the project, or after its id if the name has no letters or digits
    name = slugify(project.name) or f"project-{project.id}"
    return f"{name}-allocation.csv"
