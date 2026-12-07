"""Checking the columns and values of an uploaded cohort file.

These checks work on the text read by csv_reader. They find problems and
describe them for staff users; they do not decide whether a file with problems
is rejected, and they do not build student records.
"""

import re
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from allocations.services.csv_reader import CsvRow, CsvTable

FIRST_NAME = "first_name"
LAST_NAME = "last_name"
EMAIL = "email"
GENDER = "gender"
ETHNICITY = "ethnicity"
C_SCORE = "c_score"
AMBITION = "ambition"
SCHEDULE = "schedule"

REQUIRED_COLUMNS = (FIRST_NAME, LAST_NAME, EMAIL)
#The columns every student file needs.

MARKS_REQUIRED_COLUMNS = (EMAIL, C_SCORE)
# The columns every marks file needs. Its name column, if any, is not used.

_COLUMN_NAMES_IN_BRIEF = {C_SCORE: "c-score"}

GENDER_LABELS: dict[int, tuple[str, ...]] = {
    0: ("Not provided",),
    1: ("Woman",),
    2: ("Man",),
    3: ("Other/Non-binary",),
}
"""The gender codes from the assignment brief, with the labels allowed after them."""

ETHNICITY_LABELS: dict[int, tuple[str, ...]] = {
    0: ("Not provided",),
    1: ("Asian, or Asian British",),
    2: ("Black, Black British, Caribbean, or African",),
    # The sample data spells "ethnic" as "ethic", so both are accepted.
    3: ("Mixed, or multiple ethic groups", "Mixed, or multiple ethnic groups"),
    4: ("White",),
    5: ("Other ethnic group (e.g. Arab)",),
}
"""The ethnicity codes from the assignment brief, with the labels allowed after them."""

C_SCORE_RANGE = range(0, 101)

_CODED_VALUE = re.compile(r"(?P<code>[0-9]+)\s*(?::\s*(?P<label>.*))?", re.DOTALL)


@dataclass(frozen=True)
class ValidationProblem:
    """A problem found in an uploaded cohort file

    :param message: A description of the problem written for staff users
    :param line_number: The line of the file with the problem, or None when the
    problem concerns the file as a whole
    :param column: The column with the problem, or None when it concerns a
    whole row or the file as a whole
    :param file: The file with the problem, such as "Marks file", or None when
    only one file was uploaded
    """

    message: str
    line_number: int | None = None
    column: str | None = None
    file: str | None = None

    def __str__(self) -> str:
        location = [] if self.file is None else [self.file]
        if self.line_number is not None:
            location.append(f"{'line' if location else 'Line'} {self.line_number}")
        if self.column is not None:
            location.append(self.column)
        return f"{', '.join(location)}: {self.message}" if location else self.message


class InvalidValue(ValueError):
    """Raised when a value in the file cannot be interpreted.

    The message is written for staff users and does not name the line or column.
    """


@dataclass(frozen=True)
class ColumnLayout:
    """Where each column is found in the rows of a cohort file

    :param positions: The position of each column, by its normalised name
    :param names: The name of each column as written in the file, by its
    normalised name, for use in messages
    """

    positions: dict[str, int]
    names: dict[str, str]

    def has(self, column: str) -> bool:
        """Whether the file has the column with the given normalised name"""
        return column in self.positions

    def value(self, row: CsvRow, column: str) -> str:
        """The value of a column in a row, or "" if the file lacks the column

        :param row: A row with one value per column of the header
        :param column: The normalised name of the column
        """
        return row.cells[self.positions[column]] if self.has(column) else ""


def normalise_column_name(name: str) -> str:
    """Turn a column name into the form used to find columns

    Letter case, surrounding spaces, and the choice of space, hyphen or
    underscore between words do not matter, so "C-Score" becomes "c_score".
    """
    return re.sub(r"[\s_-]+", "_", name.strip().lower())


def check_columns(
    header: tuple[str, ...], required: tuple[str, ...] = REQUIRED_COLUMNS
) -> tuple[ColumnLayout, list[ValidationProblem]]:
    """Find the columns of a cohort file and check that the required ones exist

    Columns other than the known ones are allowed, as the brief requires.

    :param header: The column names in the first row of the file
    :param required: The columns the file needs: REQUIRED_COLUMNS for a student
    file, or MARKS_REQUIRED_COLUMNS for a marks file
    :returns: Where each column is found, and any problems with the columns
    """
    positions: dict[str, int] = {}
    names: dict[str, str] = {}
    problems: list[ValidationProblem] = []

    for position, name in enumerate(header):
        column = normalise_column_name(name)
        if not column:
            continue
        if column in positions:
            problems.append(
                ValidationProblem(
                    f'The columns "{names[column]}" and "{name}" have the same '
                    "name. Remove or rename one of them."
                )
            )
            continue
        positions[column] = position
        names[column] = name

    required_names = [_COLUMN_NAMES_IN_BRIEF.get(column, column) for column in required]
    for column, name in zip(required, required_names):
        if column not in positions:
            problems.append(
                ValidationProblem(
                    f'The required column "{name}" is missing. This file needs '
                    f"the columns {', '.join(required_names)}."
                )
            )

    return ColumnLayout(positions, names), problems


def check_rows(table: CsvTable, layout: ColumnLayout) -> list[ValidationProblem]:
    """Check the values in every row of a cohort file

    Checks that names and emails are present, that emails are valid and
    unique, and that gender, ethnicity, C-score, ambition and schedule values
    can be interpreted.
    A row with the wrong number of values is reported and not checked further,
    because its values cannot be matched safely to columns.

    :param table: The contents of the file
    :param layout: Where each column is found, from check_columns
    :returns: The problems found, in the order of the rows
    """
    problems: list[ValidationProblem] = []
    first_line_of_email: dict[str, int] = {}

    for row in table.rows:
        if not has_one_value_per_column(row, table):
            problems.append(_wrong_length_problem(row, table))
            continue

        problems.extend(_check_names(row, layout))
        problems.extend(_check_email(row, layout, first_line_of_email))
        problems.extend(_check_values(row, layout))

    return problems


def check_marks_rows(table: CsvTable, layout: ColumnLayout) -> list[ValidationProblem]:
    """Check the values in every row of a marks file

    Checks that emails are present, valid and unique, and that every row has a
    C-score: unlike in a student file, a blank C-score is a problem, as giving
    C-scores is the purpose of a marks file. Other columns are not checked.

    :param table: The contents of the file
    :param layout: Where each column is found, from check_columns
    :returns: The problems found, in the order of the rows
    """
    problems: list[ValidationProblem] = []
    first_line_of_email: dict[str, int] = {}

    for row in table.rows:
        if not has_one_value_per_column(row, table):
            problems.append(_wrong_length_problem(row, table))
            continue

        problems.extend(_check_email(row, layout, first_line_of_email))
        if layout.has(C_SCORE):
            problems.extend(_check_required_c_score(row, layout))

    return problems


def has_one_value_per_column(row: CsvRow, table: CsvTable) -> bool:
    """Whether a row's values can be matched safely to the columns of its file"""
    return len(row.cells) == len(table.header)


def parse_gender(text: str) -> int:
    """Read a gender value such as "2: Man", "2" or "0"

    :returns: The gender code, with 0 meaning not provided, also for a blank value
    :raises InvalidValue: If the value is not a known code with a matching label
    """
    return _parse_coded_value(text, GENDER_LABELS, "gender")


def parse_ethnicity(text: str) -> int:
    """Read an ethnicity value such as "1: Asian, or Asian British", "1" or "0"

    :returns: The ethnicity code, with 0 meaning not provided, also for a blank value
    :raises InvalidValue: If the value is not a known code with a matching label
    """
    return _parse_coded_value(text, ETHNICITY_LABELS, "ethnicity")


def parse_c_score(text: str) -> int | None:
    """Read a C-score, a whole number from 0 to 100

    :returns: The C-score, or None for a blank value
    :raises InvalidValue: If the value is not a whole number from 0 to 100
    """
    if not text:
        return None
    if not re.fullmatch(r"[0-9]+", text):
        raise InvalidValue(
            f'"{text}" is not a valid C-score. It must be a whole number from 0 to 100.'
        )
    score = int(text)
    if score not in C_SCORE_RANGE:
        raise InvalidValue(
            f"{score} is not a valid C-score. It must be a whole number from 0 to 100."
        )
    return score


def parse_attribute_code(text: str, attribute: str) -> int | None:
    """Read the value of an additional attribute such as "1: Exceed workload"

    The brief does not list the codes of additional attributes, so any whole
    number is accepted, with any label after it.

    :param text: The value as written in the file
    :param attribute: The name of the attribute, for use in messages
    :returns: The code, or None for a blank value or 0, which mean not provided
    :raises InvalidValue: If the value does not start with a whole number
    """
    if not text:
        return None
    match = _CODED_VALUE.fullmatch(text)
    if match is None:
        raise InvalidValue(
            f'"{text}" is not a valid {attribute}. It must be a whole number, '
            'optionally followed by a colon and a label, such as "1: Yes".'
        )
    code = int(match["code"])
    return None if code == 0 else code


def parse_ambition(text: str) -> int | None:
    """Read an ambition value such as "2: Meet workload"; see parse_attribute_code"""
    return parse_attribute_code(text, "ambition")


def parse_schedule(text: str) -> int | None:
    """Read a schedule value such as "1: Yes"; see parse_attribute_code"""
    return parse_attribute_code(text, "schedule")


def _wrong_length_problem(row: CsvRow, table: CsvTable) -> ValidationProblem:
    return ValidationProblem(
        f"This row has {len(row.cells)} values, but the file has "
        f"{len(table.header)} columns. Check for a missing or extra comma.",
        row.line_number,
    )


def _check_required_c_score(
    row: CsvRow, layout: ColumnLayout
) -> list[ValidationProblem]:
    column = layout.names[C_SCORE]
    text = layout.value(row, C_SCORE)
    if not text:
        return [ValidationProblem("This value is missing.", row.line_number, column)]
    try:
        parse_c_score(text)
    except InvalidValue as error:
        return [ValidationProblem(str(error), row.line_number, column)]
    return []


def _check_names(row: CsvRow, layout: ColumnLayout) -> list[ValidationProblem]:
    return [
        ValidationProblem(
            "This value is missing.", row.line_number, layout.names[column]
        )
        for column in (FIRST_NAME, LAST_NAME)
        if layout.has(column) and not layout.value(row, column)
    ]


def _check_email(
    row: CsvRow, layout: ColumnLayout, first_line_of_email: dict[str, int]
) -> list[ValidationProblem]:
    if not layout.has(EMAIL):
        return []

    email = layout.value(row, EMAIL)
    column = layout.names[EMAIL]
    if not email:
        return [ValidationProblem("This value is missing.", row.line_number, column)]

    try:
        validate_email(email)
    except ValidationError:
        return [
            ValidationProblem(
                f'"{email}" is not a valid email address.', row.line_number, column
            )
        ]

    key = email.casefold()
    if key in first_line_of_email:
        return [
            ValidationProblem(
                f'"{email}" is also used on line {first_line_of_email[key]}. '
                "Each student needs a unique email address.",
                row.line_number,
                column,
            )
        ]
    first_line_of_email[key] = row.line_number
    return []


def _check_values(row: CsvRow, layout: ColumnLayout) -> list[ValidationProblem]:
    problems = []
    for column, parse in (
        (GENDER, parse_gender),
        (ETHNICITY, parse_ethnicity),
        (C_SCORE, parse_c_score),
        (AMBITION, parse_ambition),
        (SCHEDULE, parse_schedule),
    ):
        if not layout.has(column):
            continue
        try:
            parse(layout.value(row, column))
        except InvalidValue as error:
            problems.append(
                ValidationProblem(str(error), row.line_number, layout.names[column])
            )
    return problems


def _parse_coded_value(
    text: str, labels: dict[int, tuple[str, ...]], attribute: str
) -> int:
    if not text:
        return 0

    match = _CODED_VALUE.fullmatch(text)
    allowed = _describe_codes(labels)
    if match is None:
        raise InvalidValue(
            f'"{text}" is not a valid {attribute}. Use one of: {allowed}.'
        )

    code = int(match["code"])
    if code not in labels:
        raise InvalidValue(
            f'"{text}" is not a valid {attribute}: there is no code {code}. '
            f"Use one of: {allowed}."
        )

    label = match["label"]
    if label is not None and _simplify(label) not in map(_simplify, labels[code]):
        raise InvalidValue(
            f'"{text}" is not a valid {attribute}: code {code} means '
            f'"{labels[code][0]}", not "{label.strip()}".'
        )
    return code


def _describe_codes(labels: dict[int, tuple[str, ...]]) -> str:
    return ", ".join(f"{code} ({names[0]})" for code, names in labels.items())


def _simplify(label: str) -> str:
    return " ".join(label.split()).casefold()