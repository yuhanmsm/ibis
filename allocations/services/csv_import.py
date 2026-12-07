"""Importing a cohort of students from uploaded CSV files.

A cohort is imported from a student file, which holds each student's names,
email and other details. Its C-scores may be in the student file itself, or in
a separate marks file. Students are matched between the two files by email address.

Uploaded files are either accepted in full or rejected in full. If any row has
a problem, no student is imported and every problem found is reported, so that
the user can correct the files in one go and upload them again. Accepting part of a
cohort would leave students out of the allocation without anyone noticing, which
the brief rules out. For the same reason, a student without a C-score in the
marks file is a problem, so that the user can add it.

Students in the marks file who are not in the student file have not registered.
They are not imported, but they are reported as a notice, as this is expected
and not something the user must correct.

Blank gender, ethnicity, C-score, ambition and schedule values in a student file
are not problems: they mean the student did not provide that information.
"""

from dataclasses import dataclass, replace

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
    MARKS_REQUIRED_COLUMNS,
    SCHEDULE,
    ColumnLayout,
    ValidationProblem,
    check_columns,
    check_marks_rows,
    check_rows,
    has_one_value_per_column,
    parse_ambition,
    parse_c_score,
    parse_ethnicity,
    parse_gender,
    parse_schedule,
)

STUDENT_FILE = "Student file"
MARKS_FILE = "Marks file"

_TEXT_FIELDS = (FIRST_NAME, LAST_NAME, EMAIL)


@dataclass(frozen=True)
class _Mark:
    email: str
    c_score: int


@dataclass(frozen=True)
class CohortImport:
    """The outcome of reading a cohort from uploaded files
    :param students: The students in the student file, in file order, or none if
    the files have problems
    :param problems: The problems found, or none if the files can be imported
    :param notices: Information the user should see that does not stop the
    import, such as students in the marks file who are not in the student file
    """

    students: tuple[StudentData, ...] = ()
    problems: tuple[ValidationProblem, ...] = ()
    notices: tuple[str, ...] = ()

    @property
    def is_valid(self) -> bool:
        # Whether the files can be imported
        return not self.problems


def read_cohort(student_file, marks_file=None) -> CohortImport:
    """Read and check a cohort, without saving anything
    :param student_file: The uploaded student file, or any object whose read()
    returns bytes
    :param marks_file: The uploaded marks file, or None if the C-scores, if any,
    are in the student file
    :returns: Every student in the student file, with C-scores from the marks
    file if there is one, or every problem found in the files
    """
    if marks_file is None:
        table, layout, problems = _read_student_file(student_file, label=None)
    else:
        table, layout, problems = _read_student_file(student_file, STUDENT_FILE)
        if layout is not None and layout.has(C_SCORE):
            problems.insert(0, _c_scores_in_both_files_problem())
        marks, marks_problems = _read_marks_file(marks_file)
        problems += marks_problems
    if problems:
        return CohortImport(problems=tuple(problems))

    students = [(row, _to_student(row, layout)) for row in table.rows]
    if marks_file is None:
        return CohortImport(students=tuple(student for _, student in students))
    return _add_marks(students, marks)


def import_cohort(project: Project, student_file, marks_file=None) -> CohortImport:
    """Read a cohort and, if it has no problems, make it the project's cohort
    The new cohort replaces any students the project already has. Its teams
    are deleted too, as they were formed from the old cohort. If the files have
    problems, the project is left unchanged.
    :param project: The project to import the cohort into
    :param student_file: The uploaded student file
    :param marks_file: The uploaded marks file, or None if there is none
    :returns: Every student imported, or every problem found
    """
    cohort = read_cohort(student_file, marks_file)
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


def _read_student_file(
    uploaded_file, label: str | None
) -> tuple[CsvTable | None, ColumnLayout | None, list[ValidationProblem]]:
    # Read and check a student file, labelling its problems with the given label
    try:
        table = read_csv(uploaded_file)
    except CsvReadError as error:
        return None, None, [ValidationProblem(str(error), file=label)]

    layout, problems = check_columns(table.header)
    problems += check_rows(table, layout)
    problems += _check_lengths(table, layout)
    if not problems and not table.rows:
        problems.append(ValidationProblem("The file has a header row but no students."))
    return table, layout, _in_line_order(problems, label)


def _read_marks_file(uploaded_file) -> tuple[list[_Mark], list[ValidationProblem]]:
    # Read and check a marks file, returning its marks in file order
    try:
        table = read_csv(uploaded_file)
    except CsvReadError as error:
        return [], [ValidationProblem(str(error), file=MARKS_FILE)]

    layout, problems = check_columns(table.header, MARKS_REQUIRED_COLUMNS)
    problems += check_marks_rows(table, layout)
    if problems:
        return [], _in_line_order(problems, MARKS_FILE)
    marks = [
        _Mark(layout.value(row, EMAIL), parse_c_score(layout.value(row, C_SCORE)))
        for row in table.rows
    ]
    return marks, []


def _add_marks(
    students: list[tuple[CsvRow, StudentData]], marks: list[_Mark]
) -> CohortImport:
    # Give each student their C-score from the marks file, matching by email
    marks_by_email = {mark.email.casefold(): mark for mark in marks}
    problems = []
    students_with_marks = []
    for row, student in students:
        mark = marks_by_email.get(student.email.casefold())
        if mark is None:
            problems.append(_missing_mark_problem(row, student))
        else:
            students_with_marks.append(replace(student, c_score=mark.c_score))
    if problems:
        return CohortImport(problems=tuple(problems))

    registered = {student.email.casefold() for _, student in students}
    unregistered = [mark for mark in marks if mark.email.casefold() not in registered]
    notices = (_unregistered_notice(unregistered),) if unregistered else ()
    return CohortImport(students=tuple(students_with_marks), notices=notices)


def _check_lengths(table: CsvTable, layout: ColumnLayout) -> list[ValidationProblem]:
    # Report names and emails too long to be stored
    problems = []
    rows = (row for row in table.rows if has_one_value_per_column(row, table))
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


def _in_line_order(
    problems: list[ValidationProblem], label: str | None
) -> list[ValidationProblem]:
    # Label problems with their file, putting problems with the whole file first
    problems = sorted(problems, key=lambda problem: problem.line_number or 0)
    return [replace(problem, file=label) for problem in problems]


def _c_scores_in_both_files_problem() -> ValidationProblem:
    return ValidationProblem(
        'This file has a "c-score" column, but a marks file was uploaded too. '
        "So that each student has only one C-score, remove the c-score column "
        "from this file, or upload it without a marks file.",
        file=STUDENT_FILE,
    )


def _missing_mark_problem(row: CsvRow, student: StudentData) -> ValidationProblem:
    return ValidationProblem(
        f"{student.first_name} {student.last_name} ({student.email}) has no "
        "C-score in the marks file. Add their C-score to the marks file.",
        row.line_number,
        file=STUDENT_FILE,
    )


def _unregistered_notice(marks: list[_Mark]) -> str:
    count = len(marks)
    students = "student is" if count == 1 else "students are"
    emails = ", ".join(mark.email for mark in marks)
    return (
        f"{count} {students} in the marks file but not in the student file, "
        f"so they will not be allocated to a team: {emails}."
    )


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