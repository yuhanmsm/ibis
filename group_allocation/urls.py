from django.contrib import admin
from django.urls import path

from allocations import views
from allocations.views import policy_views
from allocations.views.run_views import run_detail
from allocations.views.project_views import project_detail

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", views.home, name="home"),
    path("log_in/", views.log_in, name="log_in"),
    path("log_out/", views.log_out, name="log_out"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/new/", views.project_create, name="project_create"),
    path(
        "dashboard/<int:project_id>/policies/",
        policy_views.define_policies,
        name="policies",
    ),
    path(
        "dashboard/<int:project_id>/generate/",
        views.generate_allocation_view,
        name="generate_allocation",
    ),
    path(
    "dashboard/<int:project_id>/",
    project_detail,
    name="project_detail",
    ),
    path(
    "dashboard/<int:project_id>/runs/<int:run_id>/",
    run_detail,
    name="run_detail",
    ),
    path(
        "dashboard/<int:project_id>/export/",
        views.project_export,
        name="project_export",
    ),
    path(
        "dashboard/<int:project_id>/delete/",
        views.project_delete,
        name="project_delete",
    ),
    path("profile/", views.profile, name="profile"),
    path("password/", views.password, name="password"),
    path("users/", views.user_list, name="user_list"),
    path("users/create/", views.user_create, name="user_create"),
    path("users/<int:user_id>/", views.user_detail, name="user_detail"),
    path("users/<int:user_id>/update/", views.user_update, name="user_update"),
    path("users/<int:user_id>/delete/", views.user_delete, name="user_delete"),
]