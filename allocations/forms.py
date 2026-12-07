from typing import Literal

from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    SetPasswordMixin,
    UserCreationForm,
)

from allocations.models import User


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


class PolicyForm(BootstrapFormMixin, forms.Form):
    min_size: int = forms.IntegerField(
        label="Minimum team size",
        min_value=1,
        initial=4,
        help_text="The minimum number of people in each team.",
    )

    max_size: int = forms.IntegerField(
        label="Maximum team size",
        min_value=1,
        initial=5,
        help_text="The maximum number of people in each team.",
    )

    use_gender_policy: bool = forms.BooleanField(
        required=False, initial=True, label="Use this policy"
    )

    gender_priority: int = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=100,
        initial=80,
        label="Priority (0-100) ",
    )

    use_ethnicity_policy: bool = forms.BooleanField(
        required=False, initial=True, label="Use this policy"
    )

    ethnicity_priority: int = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=100,
        initial=70,
        label="Priority (0-100) ",
    )

    attainment_spread: int = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=100,
        initial=True,
        label="Spread between scores (0-100) ",
    )

    attainment_priority: int = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=100,
        initial=50,
        label="Priority (0-100) ",
    )

    attribute: Literal["", "None", "ambition", "Ambition", "schedule", "Schedule"] = (
        forms.ChoiceField(
            required=False,
            choices=[("", "None"), ("ambition", "Ambition"), ("schedule", "Schedule")],
            label="Attribute members should share",
        )
    )

    attribute_priority: int = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=100,
        initial=30,
        label="Priority (0-100) ",
    )
