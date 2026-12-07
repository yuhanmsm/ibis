"""Exporting the teams of a project to a CSV file.

The file has the columns: first_name, last_name, email and team. Every 
student of the project is included, so that none are lost from the 
export; a student who is not in a team has an empty team value.
"""

import csv
from typing import Protocol

from django.db.models import F

from allocations.models import Project

EXPORT_COLUMNS = ("first_name", "last_name", "email", "team")


class TextWriter(Protocol):
    # Anything text can be written to, such as an open file or an HttpResponse

    def write(self, text: str, /) -> object: ...


def allocation_rows(project: Project) -> list[tuple[str, str, str, str]]:
    """The rows of the allocation export of a project, without the header

    Rows are grouped by team, in the order the teams were created, so that
    "Team 2" comes before "Team 10". Within a team, students keep the order of
    the uploaded file, as done in the sample output. Students who are not in 
    a team come last.
    :param project: The project to export
    :returns: One row of first name, last name, email and team name per student
    """
    students = project.students.select_related("team").order_by(
        F("team_id").asc(nulls_last=True), "id"
    )
    return [
        (
            student.first_name,
            student.last_name,
            student.email,
            student.team.name if student.team else "",
        )
        for student in students
    ]


def write_allocation_csv(project: Project, output: TextWriter) -> None:
    """Write the allocation export of a project as CSV, with a header row
    :param project: The project to export
    :param output: Where to write the CSV text, such as an open text file or a
    Django HttpResponse
    """
    writer = csv.writer(output)
    writer.writerow(EXPORT_COLUMNS)
    writer.writerows(allocation_rows(project))