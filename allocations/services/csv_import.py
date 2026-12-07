"""Importing a cohort of students from an uploaded CSV file.

An uploaded file is either accepted in full or rejected in full. If any row has
a problem, no student is imported and every problem found is reported, so that
the user can correct the file in one go and upload it again. Accepting part of a
cohort would leave students out of the allocation without anyone noticing, which
the brief rules out.

Blank gender, ethnicity, C-score, ambition and schedule values are not problems:
they mean the student did not provide that information.
"""

from dataclasses import dataclass

from django.db import transaction

from allocations.models import Project, Student
from allocations.services.allocation_data import StudentData
from allocations.services.csv_reader import CsvReadError, CsvRow, CsvTable, read_csv
from allocations.services.csv_validation import (
    AMBITION,
    C_SCORE,
    EMAIL,
    ETHNICITY,
    FIRST_NAME,
    GENDER,
    LAST_NAME,
    SCHEDULE,
    ColumnLayout,
    ValidationProblem,
    check_columns,
    check_rows,
    parse_ambition,
    parse_c_score,
    parse_ethnicity,
    parse_gender,
    parse_schedule,
)

_TEXT_FIELDS = (FIRST_NAME, LAST_NAME, EMAIL)


@dataclass(frozen=True)
class CohortImport:
    """The outcome of reading a cohort file
    :param students: The students in the file, in file order, or none if the
    file has problems
    :param problems: The problems found, or none if the file can be imported
    """

    students: tuple[StudentData, ...] = ()
    problems: tuple[ValidationProblem, ...] = ()

    @property
    def is_valid(self) -> bool:
        # Whether the file can be imported
        return not self.problems


def read_cohort(uploaded_file) -> CohortImport:
    """Read and check a cohort file, without saving anything
    :param uploaded_file: The uploaded file, or any object whose read() returns
    bytes
    :returns: Every student in the file, or every problem found in it
    """
    try:
        table = read_csv(uploaded_file)
    except CsvReadError as error:
        return CohortImport(problems=(ValidationProblem(str(error)),))

    layout, problems = check_columns(table.header)
    problems += check_rows(table, layout)
    problems += _check_lengths(table, layout)
    if not problems and not table.rows:
        problems.append(ValidationProblem("The file has a header row but no students."))
    if problems:
        problems.sort(key=lambda problem: problem.line_number or 0)
        return CohortImport(problems=tuple(problems))

    return CohortImport(students=tuple(_to_student(row, layout) for row in table.rows))


def import_cohort(project: Project, uploaded_file) -> CohortImport:
    """Read a cohort file and, if it has no problems, make it the project's cohort
    The new cohort replaces any students the project already has. Its teams
    are deleted too, as they were formed from the old cohort. If the file has
    problems, the project is left unchanged.
    :param project: The project to import the cohort into
    :param uploaded_file: The uploaded file
    :returns: Every student imported, or every problem found
    """
    cohort = read_cohort(uploaded_file)
    if cohort.is_valid:
        save_cohort(project, cohort.students)
    return cohort


def save_cohort(project: Project, students: tuple[StudentData, ...]) -> None:
    """Replace a project's students and teams with the given students
    Everything is saved in one transaction, so a failure part-way leaves the
    project as it was.
    """
    with transaction.atomic():
        project.teams.all().delete()
        project.students.all().delete()
        Student.objects.bulk_create(
            Student(
                project=project,
                first_name=student.first_name,
                last_name=student.last_name,
                email=student.email,
                gender=student.gender,
                ethnicity=student.ethnicity,
                c_score=student.c_score,
                ambition=student.ambition,
                schedule=student.schedule,
            )
            for student in students
        )


def _check_lengths(table: CsvTable, layout: ColumnLayout) -> list[ValidationProblem]:
    # Report names and emails too long to be stored
    problems = []
    rows = (row for row in table.rows if len(row.cells) == len(table.header))
    for row in rows:
        for column in (column for column in _TEXT_FIELDS if layout.has(column)):
            max_length = Student._meta.get_field(column).max_length
            value = layout.value(row, column)
            if len(value) > max_length:
                problems.append(
                    ValidationProblem(
                        f"This value has {len(value)} characters, more than the "
                        f"limit of {max_length}.",
                        row.line_number,
                        layout.names[column],
                    )
                )
    return problems


def _to_student(row: CsvRow, layout: ColumnLayout) -> StudentData:
    # Build a student from a row that has passed every check
    return StudentData(
        first_name=layout.value(row, FIRST_NAME),
        last_name=layout.value(row, LAST_NAME),
        email=layout.value(row, EMAIL),
        gender=parse_gender(layout.value(row, GENDER)),
        ethnicity=parse_ethnicity(layout.value(row, ETHNICITY)),
        c_score=parse_c_score(layout.value(row, C_SCORE)),
        ambition=parse_ambition(layout.value(row, AMBITION)),
        schedule=parse_schedule(layout.value(row, SCHEDULE)),
    )
