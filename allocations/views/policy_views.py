from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http.request import HttpRequest
from django.shortcuts import get_object_or_404, redirect, render

from allocations.forms import PolicyForm
from allocations.models import Project, ProjectPolicyConfig


@login_required
def define_policies(request: HttpRequest, project_id: int):
    project: Project = get_object_or_404(Project, id=project_id, owner=request.user)
    config: ProjectPolicyConfig
    config, _ = ProjectPolicyConfig.objects.get_or_create(project=project)

    if request.method == "POST":
        form = PolicyForm(request.POST, instance=config)
        if form.is_valid():
            form.save()
            messages.success(request, "Allocation policy configurations saved.")
            # TODO: merge by replacing this with the allocation generator page
            return redirect("dashboard")
    else:
        form = PolicyForm(instance=config)

    return render(
        request,
        "define_policies.html",
        {"form": form, "project": project},
    )
