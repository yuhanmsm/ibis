from pathlib import Path

from django.test import SimpleTestCase

from allocations.services.csv_reader import CsvRow, CsvTable, read_csv
from allocations.services.csv_validation import (
    MARKS_REQUIRED_COLUMNS,
    InvalidValue,
    ValidationProblem,
    check_columns,
    check_marks_rows,
    check_rows,
    normalise_column_name,
    parse_ambition,
    parse_attribute_code,
    parse_c_score,
    parse_ethnicity,
    parse_gender,
    parse_schedule,
)

FIXTURES = Path(__file__).parent.parent / "fixtures"
SAMPLE_COHORT = FIXTURES / "sample_student_cohort_data.csv"
SAMPLE_REGISTRATIONS = FIXTURES / "sample_registrations_file.csv"
SAMPLE_MARKS = FIXTURES / "sample_marks_file.csv"

HEADER = ("first_name", "last_name", "email", "gender", "ethnicity", "c-score")


def make_table(*rows: tuple[str, ...], header: tuple[str, ...] = HEADER) -> CsvTable:
    """Create a table whose rows are on lines 2, 3, 4 and so on."""
    return CsvTable(
        header, tuple(CsvRow(line, cells) for line, cells in enumerate(rows, start=2))
    )


def row(
    first_name="Ada",
    last_name="Lovelace",
    email="ada@example.org",
    gender="1: Woman",
    ethnicity="4: White",
    c_score="70",
) -> tuple[str, ...]:
    """Create the values of a valid row for HEADER, changing any given ones."""
    return (first_name, last_name, email, gender, ethnicity, c_score)


def problems_in(*rows: tuple[str, ...], header: tuple[str, ...] = HEADER):
    table = make_table(*rows, header=header)
    layout, column_problems = check_columns(table.header)
    return column_problems + check_rows(table, layout)


class SampleCohortTest(SimpleTestCase):
    def test_sample_file_has_no_problems(self):
        with SAMPLE_COHORT.open("rb") as file:
            table = read_csv(file)
        layout, column_problems = check_columns(table.header)
        self.assertEqual(column_problems, [])
        self.assertEqual(check_rows(table, layout), [])


class NormaliseColumnNameTest(SimpleTestCase):
    def test_ignores_case_spaces_and_word_separators(self):
        for name in ("c-score", "c_score", "C-Score", " c score ", "C__SCORE"):
            with self.subTest(name=name):
                self.assertEqual(normalise_column_name(name), "c_score")


class CheckColumnsTest(SimpleTestCase):
    def test_accepts_required_columns_only(self):
        layout, problems = check_columns(("first_name", "last_name", "email"))
        self.assertEqual(problems, [])
        self.assertFalse(layout.has("gender"))

    def test_accepts_extra_columns(self):
        layout, problems = check_columns(HEADER + ("schedule", "ambition"))
        self.assertEqual(problems, [])
        self.assertEqual(layout.positions["ambition"], 7)

    def test_finds_columns_in_any_order_and_spelling(self):
        layout, problems = check_columns(
            ("Email", "C-Score", "Last Name", "FIRST_NAME")
        )
        self.assertEqual(problems, [])
        self.assertEqual(layout.positions["email"], 0)
        self.assertEqual(layout.positions["c_score"], 1)
        self.assertEqual(layout.names["c_score"], "C-Score")

    def test_reports_each_missing_required_column(self):
        _, problems = check_columns(("first_name", "gender"))
        messages = [problem.message for problem in problems]
        self.assertEqual(len(messages), 2)
        self.assertIn('"last_name" is missing', messages[0])
        self.assertIn('"email" is missing', messages[1])

    def test_reports_columns_with_the_same_name(self):
        _, problems = check_columns(("first_name", "last_name", "email", "Email"))
        self.assertEqual(len(problems), 1)
        self.assertIn('"email" and "Email" have the same name', problems[0].message)

    def test_ignores_unnamed_columns(self):
        _, problems = check_columns(("first_name", "last_name", "email", "", ""))
        self.assertEqual(problems, [])

    def test_missing_column_problems_concern_the_whole_file(self):
        _, problems = check_columns(())
        self.assertTrue(all(problem.line_number is None for problem in problems))


class CheckRowsTest(SimpleTestCase):
    def test_accepts_valid_rows(self):
        self.assertEqual(
            problems_in(row(), row(first_name="Grace", email="grace@example.org")), []
        )

    def test_reports_row_with_too_few_values(self):
        problems = problems_in(row(), ("Grace", "Hopper"))
        self.assertEqual(len(problems), 1)
        self.assertEqual(problems[0].line_number, 3)
        self.assertIn("has 2 values, but the file has 6 columns", problems[0].message)

    def test_reports_row_with_too_many_values(self):
        problems = problems_in(row() + ("extra",))
        self.assertIn("has 7 values", problems[0].message)

    def test_does_not_check_values_of_row_with_wrong_length(self):
        problems = problems_in(("", "", "", "9"))
        self.assertEqual(len(problems), 1)

    def test_reports_missing_names(self):
        problems = problems_in(row(first_name="", last_name=""))
        self.assertEqual(
            problems,
            [
                ValidationProblem("This value is missing.", 2, "first_name"),
                ValidationProblem("This value is missing.", 2, "last_name"),
            ],
        )

    def test_reports_problems_in_every_row(self):
        problems = problems_in(
            row(gender="9"), row(email="grace@example.org", c_score="101")
        )
        self.assertEqual([problem.line_number for problem in problems], [2, 3])

    def test_skips_checks_for_columns_the_file_lacks(self):
        header = ("first_name", "last_name", "email")
        self.assertEqual(
            problems_in(("Ada", "Lovelace", "ada@example.org"), header=header), []
        )

    def test_checks_rows_of_file_without_email_column(self):
        header = ("first_name", "last_name", "gender")
        problems = problems_in(("Ada", "Lovelace", "9"), header=header)
        self.assertEqual(len(problems), 2)
        self.assertIn('"email" is missing', problems[0].message)
        self.assertEqual(problems[1].column, "gender")

    def test_uses_column_names_as_written_in_file(self):
        header = ("First Name", "last_name", "email")
        problems = problems_in(("", "Lovelace", "ada@example.org"), header=header)
        self.assertEqual(problems[0].column, "First Name")


class CheckEmailTest(SimpleTestCase):
    def test_reports_missing_email(self):
        self.assertEqual(
            problems_in(row(email="")),
            [ValidationProblem("This value is missing.", 2, "email")],
        )

    def test_reports_invalid_email(self):
        for email in ("ada", "ada@", "@example.org", "ada example@example.org"):
            with self.subTest(email=email):
                problems = problems_in(row(email=email))
                self.assertIn("is not a valid email address", problems[0].message)

    def test_reports_duplicate_email_with_line_of_first_use(self):
        problems = problems_in(row(), row(first_name="Grace"), row(first_name="Mary"))
        self.assertEqual([problem.line_number for problem in problems], [3, 4])
        self.assertIn("also used on line 2", problems[0].message)
        self.assertIn("also used on line 2", problems[1].message)

    def test_treats_emails_differing_in_case_as_duplicates(self):
        problems = problems_in(row(), row(email="ADA@Example.org"))
        self.assertEqual(len(problems), 1)
        self.assertEqual(problems[0].line_number, 3)


class CheckCodedValuesTest(SimpleTestCase):
    def test_reports_invalid_gender_in_gender_column(self):
        problems = problems_in(row(gender="4"))
        self.assertEqual(problems[0].column, "gender")
        self.assertIn("there is no code 4", problems[0].message)

    def test_reports_invalid_ethnicity_in_ethnicity_column(self):
        problems = problems_in(row(ethnicity="1: White"))
        self.assertEqual(problems[0].column, "ethnicity")

    def test_reports_invalid_c_score_in_c_score_column(self):
        problems = problems_in(row(c_score="abc"))
        self.assertEqual(problems[0].column, "c-score")

    def test_reports_every_invalid_value_in_a_row(self):
        problems = problems_in(row(gender="x", ethnicity="x", c_score="x"))
        self.assertEqual(
            [problem.column for problem in problems], ["gender", "ethnicity", "c-score"]
        )

    def test_accepts_blank_optional_values(self):
        self.assertEqual(problems_in(row(gender="", ethnicity="", c_score="")), [])


class ParseGenderTest(SimpleTestCase):
    def test_reads_codes_with_and_without_labels(self):
        cases = {
            "1: Woman": 1,
            "2: Man": 2,
            "3: Other/Non-binary": 3,
            "0": 0,
            "2": 2,
            "0: Not provided": 0,
            "2 : Man": 2,
            "2:man": 2,
            "3:  other/non-binary ": 3,
        }
        for text, code in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_gender(text), code)

    def test_reads_blank_as_not_provided(self):
        self.assertEqual(parse_gender(""), 0)

    def test_rejects_invalid_values(self):
        cases = {
            "4": "there is no code 4",
            "2: Woman": 'code 2 means "Man", not "Woman"',
            "2:": 'code 2 means "Man", not ""',
            "Man": "is not a valid gender",
            "-1": "is not a valid gender",
            "1.0": "is not a valid gender",
            "٢": "is not a valid gender",
        }
        for text, message in cases.items():
            with self.subTest(text=text):
                with self.assertRaisesMessage(InvalidValue, message):
                    parse_gender(text)

    def test_lists_valid_codes_in_message(self):
        with self.assertRaisesMessage(InvalidValue, "1 (Woman), 2 (Man)"):
            parse_gender("Man")


class ParseEthnicityTest(SimpleTestCase):
    def test_reads_every_value_in_sample_file(self):
        cases = {
            "1: Asian, or Asian British": 1,
            "2 : Black, Black British, Caribbean, or African": 2,
            "3 : Mixed, or multiple ethic groups": 3,
            "4: White": 4,
            "5 : Other ethnic group (e.g. Arab)": 5,
            "0": 0,
        }
        for text, code in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_ethnicity(text), code)

    def test_accepts_correct_spelling_of_ethnic(self):
        self.assertEqual(parse_ethnicity("3: Mixed, or multiple ethnic groups"), 3)

    def test_reads_blank_as_not_provided(self):
        self.assertEqual(parse_ethnicity(""), 0)

    def test_rejects_invalid_values(self):
        for text in ("6", "4: Asian", "White", "1; Asian, or Asian British"):
            with self.subTest(text=text):
                with self.assertRaises(InvalidValue):
                    parse_ethnicity(text)


class ParseCScoreTest(SimpleTestCase):
    def test_reads_whole_numbers_from_0_to_100(self):
        for text, score in (("0", 0), ("57", 57), ("100", 100), ("007", 7)):
            with self.subTest(text=text):
                self.assertEqual(parse_c_score(text), score)

    def test_reads_blank_as_not_provided(self):
        self.assertIsNone(parse_c_score(""))

    def test_rejects_values_out_of_range(self):
        for text in ("101", "1000"):
            with self.subTest(text=text):
                with self.assertRaisesMessage(InvalidValue, "from 0 to 100"):
                    parse_c_score(text)

    def test_rejects_values_that_are_not_whole_numbers(self):
        for text in ("-1", "57.5", "57.0", "abc", "1e2", "+5", "٥٧"):
            with self.subTest(text=text):
                with self.assertRaisesMessage(InvalidValue, "not a valid C-score"):
                    parse_c_score(text)


class ValidationProblemTest(SimpleTestCase):
    def test_describes_problem_with_line_and_column(self):
        problem = ValidationProblem("This value is missing.", 14, "email")
        self.assertEqual(str(problem), "Line 14, email: This value is missing.")

    def test_describes_problem_with_line_only(self):
        self.assertEqual(str(ValidationProblem("Too short.", 3)), "Line 3: Too short.")

    def test_describes_problem_with_whole_file(self):
        self.assertEqual(str(ValidationProblem("Empty.")), "Empty.")


class ParseAttributeCodeTest(SimpleTestCase):
    def test_reads_every_ambition_value_in_sample_file(self):
        cases = {
            "1: Exceed workload": 1,
            "2: Meet workload": 2,
            "3: Reduce workload": 3,
            "0": None,
        }
        for text, code in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_ambition(text), code)

    def test_reads_every_schedule_value_in_sample_file(self):
        self.assertEqual(parse_schedule("1: Yes"), 1)
        self.assertEqual(parse_schedule("2: No"), 2)

    def test_reads_blank_and_zero_as_not_provided(self):
        for text in ("", "0", "0: Not provided", "00"):
            with self.subTest(text=text):
                self.assertIsNone(parse_attribute_code(text, "ambition"))

    def test_accepts_any_code_and_label(self):
        self.assertEqual(parse_attribute_code("7 : Anything at all", "ambition"), 7)

    def test_rejects_values_without_a_leading_code(self):
        for text in ("Yes", "-1", "1.5", "1; Yes"):
            with self.subTest(text=text):
                with self.assertRaisesMessage(InvalidValue, "not a valid schedule"):
                    parse_attribute_code(text, "schedule")


class CheckAttributeValuesTest(SimpleTestCase):
    header = HEADER + ("schedule", "ambition")

    def test_reports_invalid_additional_attributes(self):
        problems = problems_in(row() + ("Yes", "lots"), header=self.header)
        self.assertEqual(
            [problem.column for problem in problems], ["ambition", "schedule"]
        )

    def test_accepts_valid_additional_attributes(self):
        self.assertEqual(problems_in(row() + ("1: Yes", "0"), header=self.header), [])


class SampleRegistrationsAndMarksTest(SimpleTestCase):
    def test_sample_registrations_file_has_no_problems(self):
        with SAMPLE_REGISTRATIONS.open("rb") as file:
            table = read_csv(file)
        layout, column_problems = check_columns(table.header)
        self.assertEqual(column_problems + check_rows(table, layout), [])

    def test_sample_marks_file_has_no_problems(self):
        with SAMPLE_MARKS.open("rb") as file:
            table = read_csv(file)
        layout, column_problems = check_columns(table.header, MARKS_REQUIRED_COLUMNS)
        self.assertEqual(column_problems + check_marks_rows(table, layout), [])


class CheckMarksColumnsTest(SimpleTestCase):
    def test_accepts_email_and_c_score_with_or_without_name(self):
        for header in (("email", "c-score"), ("name", "email", "c-score")):
            with self.subTest(header=header):
                _, problems = check_columns(header, MARKS_REQUIRED_COLUMNS)
                self.assertEqual(problems, [])

    def test_does_not_require_names(self):
        _, problems = check_columns(("email", "C_Score"), MARKS_REQUIRED_COLUMNS)
        self.assertEqual(problems, [])

    def test_reports_missing_c_score_column_by_its_name_in_the_brief(self):
        _, problems = check_columns(("name", "email"), MARKS_REQUIRED_COLUMNS)
        self.assertEqual(len(problems), 1)
        self.assertIn('"c-score" is missing', problems[0].message)
        self.assertIn("the columns email, c-score", problems[0].message)

    def test_reports_missing_email_column(self):
        _, problems = check_columns(("name", "c-score"), MARKS_REQUIRED_COLUMNS)
        self.assertIn('"email" is missing', problems[0].message)


MARKS_HEADER = ("name", "email", "c-score")


def marks_problems_in(*rows: tuple[str, ...], header: tuple[str, ...] = MARKS_HEADER):
    table = make_table(*rows, header=header)
    layout, column_problems = check_columns(table.header, MARKS_REQUIRED_COLUMNS)
    return column_problems + check_marks_rows(table, layout)


class CheckMarksRowsTest(SimpleTestCase):
    def test_accepts_valid_rows(self):
        self.assertEqual(
            marks_problems_in(
                ("Lovelace, Ada", "ada@example.org", "70"),
                ("Hopper, Grace", "grace@example.org", "0"),
            ),
            [],
        )

    def test_does_not_check_names(self):
        self.assertEqual(marks_problems_in(("", "ada@example.org", "70")), [])

    def test_reports_missing_c_score(self):
        self.assertEqual(
            marks_problems_in(("Lovelace, Ada", "ada@example.org", "")),
            [ValidationProblem("This value is missing.", 2, "c-score")],
        )

    def test_reports_invalid_c_scores(self):
        for c_score in ("101", "-1", "57.5", "abc"):
            with self.subTest(c_score=c_score):
                problems = marks_problems_in(("Ada", "ada@example.org", c_score))
                self.assertIn("not a valid C-score", problems[0].message)
                self.assertEqual(problems[0].column, "c-score")

    def test_reports_missing_invalid_and_duplicate_emails(self):
        problems = marks_problems_in(
            ("Ada", "", "70"),
            ("Ada", "ada", "70"),
            ("Ada", "ada@example.org", "70"),
            ("Ada", "ADA@example.org", "71"),
        )
        self.assertEqual([problem.line_number for problem in problems], [2, 3, 5])
        self.assertIn("also used on line 4", problems[2].message)

    def test_reports_row_with_wrong_number_of_values(self):
        problems = marks_problems_in(("Lovelace", "Ada", "ada@example.org", "70"))
        self.assertEqual(len(problems), 1)
        self.assertIn("has 4 values, but the file has 3 columns", problems[0].message)

    def test_reports_every_problem_in_a_row(self):
        problems = marks_problems_in(("Ada", "ada", "x"))
        self.assertEqual([problem.column for problem in problems], ["email", "c-score"])

    def test_checks_rows_of_file_without_c_score_column(self):
        problems = marks_problems_in(("Ada", "ada"), header=("name", "email"))
        self.assertEqual(len(problems), 2)
        self.assertIn('"c-score" is missing', problems[0].message)
        self.assertEqual(problems[1].column, "email")


class ValidationProblemWithFileTest(SimpleTestCase):
    def test_describes_problem_with_file_line_and_column(self):
        problem = ValidationProblem(
            "This value is missing.", 14, "c-score", "Marks file"
        )
        self.assertEqual(
            str(problem), "Marks file, line 14, c-score: This value is missing."
        )

    def test_describes_problem_with_file_and_line(self):
        problem = ValidationProblem("No C-score.", 3, file="Student file")
        self.assertEqual(str(problem), "Student file, line 3: No C-score.")

    def test_describes_problem_with_whole_file(self):
        problem = ValidationProblem("The file is empty.", file="Marks file")
        self.assertEqual(str(problem), "Marks file: The file is empty.")