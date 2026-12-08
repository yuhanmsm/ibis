from typing import Any, override

from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    SetPasswordMixin,
    UserCreationForm,
)
from django.db import models

from allocations.models import Project, ProjectPolicyConfig, User


class BootstrapFormMixin:
    """Add Bootstrap's CSS classes to the input widgets of a form."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class LogInForm(BootstrapFormMixin, AuthenticationForm):
    """Form to log in with a username and password."""


class PasswordForm(BootstrapFormMixin, PasswordChangeForm):
    """Form for a logged in user to change their own password."""

    # Replace Django's new_password1 and new_password2 fields with clearer names.
    new_password1 = None
    new_password2 = None
    new_password, new_password_confirmation = SetPasswordMixin.create_password_fields(
        label1="New password", label2="New password confirmation"
    )
    field_order = ["old_password", "new_password", "new_password_confirmation"]

    def clean(self):
        self.validate_passwords("new_password", "new_password_confirmation")
        self.validate_password_for_user(self.user, "new_password_confirmation")
        return super().clean()

    def save(self, commit=True):
        return self.set_password_and_save(self.user, "new_password", commit=commit)


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    """Form for a logged in user to edit their own profile."""

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email"]


class UserCreateForm(BootstrapFormMixin, UserCreationForm):
    """Form for a superuser to create a new user, including a password."""

    # Replace Django's password1 and password2 fields with clearer names.
    password1 = None
    password2 = None
    password, password_confirmation = SetPasswordMixin.create_password_fields()

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "is_superuser"]

    def validate_passwords(
        self,
        password1_field_name="password",
        password2_field_name="password_confirmation",
    ):
        super().validate_passwords(password1_field_name, password2_field_name)

    def validate_password_for_user(
        self, user, password_field_name="password_confirmation"
    ):
        super().validate_password_for_user(user, password_field_name)

    def set_password_and_save(self, user, password_field_name="password", commit=True):
        return super().set_password_and_save(user, password_field_name, commit)


class UserUpdateForm(BootstrapFormMixin, forms.ModelForm):
    """Form for a superuser to update the details of any user."""

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "is_superuser"]


class PolicyForm(forms.ModelForm, BootstrapFormMixin):
    class Meta:
        model: models.Model = ProjectPolicyConfig
        exclude: list[str] = ["project"]
        labels: dict[str, str] = {
            "min_team_size": "Minimum team size",
            "max_team_size": "Maximum team size",
            "team_size_priority": "Priority (0–100, 0 = disabled)",
            "team_size_hard_condition": "Hard constraint (reject any allocation that cannot fulfill this condition)",
            "gender_priority": "Priority (0–100, 0 = disabled)",
            "gender_hard_condition": "Hard constraint (reject any allocation that cannot fulfill this condition)",
            "ethnicity_diversity_min_categories": "Minimum distinct ethnicities per team",
            "ethnicity_diversity_priority": "Priority (0–100, 0 = disabled)",
            "ethnicity_diversity_hard_condition": "Hard constraint (reject any allocation that cannot fulfill this condition)",
            "prior_attainment_max_spread": "Spread between scores (0-100)",
            "prior_attainment_priority": "Priority (0–100, 0 = disabled)",
            "prior_attainment_hard_condition": "Hard constraint (reject any allocation that cannot fulfill this condition)",
            "ambition_priority": "Priority (0–100, 0 = disabled)",
            "ambition_hard_condition": "Hard constraint (reject any allocation that cannot fulfill this condition)",
            "schedule_priority": "Priority (0–100, 0 = disabled)",
            "schedule_hard_condition": "Hard constraint (reject any allocation that cannot fulfill this condition)",
        }
        help_texts: dict[str, str] = {
            "min_team_size": "The minimum number of people in each team.",
            "max_team_size": "The maximum number of people in each team.",
            "team_size_priority": "Set to 0 to disable as a soft preference.",
            "gender_priority": "Weight for avoiding a solo disclosed gender in a team.",
            "ethnicity_diversity_min_categories": "Minimum number of distinct disclosed ethnicities per team.",
            "ethnicity_diversity_priority": "Weight for promoting ethnic diversity per team.",
            "prior_attainment_max_spread": "Maximum allowed score difference within a team.",
            "prior_attainment_priority": "Weight for keeping team scores within the spread.",
            "ambition_priority": "Weight for grouping students with the same ambition level.",
            "schedule_priority": "Weight for grouping students with the same schedule.",
        }

    @override
    def clean(self) -> dict[str, Any]:
        cleaned_data: dict[str, Any] = super().clean()
        min_size: int | None = cleaned_data.get("min_team_size")
        max_size: int | None = cleaned_data.get("max_team_size")
        if min_size is not None and max_size is not None and min_size > max_size:
            self.add_error(
                "max_team_size",
                "Maximum team size must be greater than or equal to minimum team size.",
            )
        return cleaned_data


class ProjectCreateForm(BootstrapFormMixin, forms.ModelForm):
    """Form to create a project from a student file and, optionally, a marks file.

    The form only checks that the files are CSV files. Their contents are
    checked by the importer, which reports every problem it finds.
    """

    student_file = forms.FileField(
        label="Student file",
        help_text="One row per student, with their names, email and details.",
        widget=forms.FileInput(attrs={"accept": ".csv"}),
    )
    marks_file = forms.FileField(
        label="Marks file",
        required=False,
        help_text="Only needed if the student file has no c-score column.",
        widget=forms.FileInput(attrs={"accept": ".csv"}),
    )

    class Meta:
        model = Project
        fields = ["name"]
        labels = {"name": "Project name"}

    def clean_student_file(self):
        return _require_csv_file(self.cleaned_data["student_file"])

    def clean_marks_file(self):
        marks_file = self.cleaned_data.get("marks_file")
        if marks_file is None:
            return None
        return _require_csv_file(marks_file)


def _require_csv_file(uploaded_file):
    # Reject files whose name does not end in .csv, in any letter case
    if not uploaded_file.name.lower().endswith(".csv"):
        raise forms.ValidationError(
            f'"{uploaded_file.name}" is not a CSV file. Choose a file ending in .csv.'
        )
    return uploaded_file