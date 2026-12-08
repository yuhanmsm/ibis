from django.urls import reverse

from allocations.models import User
from allocations.services.allocation_data import StudentData, TeamData

PASSWORD = "Allocation123"


def create_user(
    username="johndoe", first_name="John", last_name="Doe", is_superuser=False
):
    """Create a user with the given details and the password PASSWORD."""
    return User.objects.create_user(
        username=username,
        first_name=first_name,
        last_name=last_name,
        email=f"{username}@example.org",
        password=PASSWORD,
        is_superuser=is_superuser,
    )


def create_superuser():
    """Create the superuser Jane Doe, as in the seed command."""
    return create_user("janedoe", "Jane", "Doe", is_superuser=True)


def logged_in_user_id(client):
    """Return the id of the user logged in on a test client, or None."""
    user_id = client.session.get("_auth_user_id")
    if user_id is None:
        return None
    return int(user_id)


def log_in_url_for(url):
    """Return the log in URL that @login_required redirects to from url."""
    return f"{reverse('log_in')}?next={url}"


def messages_in(response):
    """Return the texts of the messages shown in a response."""
    return [str(message) for message in response.context["messages"]]


def make_student(
    email: str = "student@example.org",
    first_name: str = "Test",
    last_name: str = "Student",
    gender: int = 0,
    ethnicity: int = 0,
    c_score: int | None = 70,
    ambition: int | None = 0,
    schedule: int | None = 0,
) -> StudentData:
    """Create a StudentData instance with defaults for unit tests."""
    return StudentData(
        first_name=first_name,
        last_name=last_name,
        email=email,
        gender=gender,
        ethnicity=ethnicity,
        c_score=c_score,
        ambition=ambition,
        schedule=schedule
    )


def make_team(
        name: str = "Team 1",
        *,
        c_scores: tuple[int | None, ...] | None = None,
        genders: tuple[int, ...] | None = None,
        ethnicities: tuple[int, ...] | None = None, 
        size: int | None = None,
        ambitions: tuple[int, ...] | None = None,
        schedules: tuple[int, ...] | None = None, 
    ) -> TeamData:

    """Create a TeamData populated with students having the given c-scores, genders and/or ethnicities."""

    num_students = (size if size is not None else 
                    max((len(values) for values in (c_scores, genders, ethnicities, ambitions, schedules) if values is not None), default=0))

    members = [
        make_student(
            email=f"{name.lower().replace(' ', '')}_s{i}@example.org",
            c_score=c_scores[i - 1] if c_scores and i <= len(c_scores) else None,
            gender=genders[i - 1] if genders and i <= len(genders) else None,
            ethnicity=ethnicities[i - 1] if ethnicities and i <= len(ethnicities) else None,
            ambition=ambitions[i - 1] if ambitions and i <= len(ambitions) else None,
            schedule=schedules[i - 1] if schedules and i <= len(schedules) else None,
        )
        for i in range(1, num_students + 1)
    ]
    return TeamData(name=name, members=members)

