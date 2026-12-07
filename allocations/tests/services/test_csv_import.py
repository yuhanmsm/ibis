from collections import Counter
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase

from allocations.models import Project, Student, Team
from allocations.services.allocation_data import StudentData
from allocations.services.csv_import import import_cohort, read_cohort, save_cohort
from allocations.tests.helpers import create_user

FIXTURES = Path(__file__).parent.parent / "fixtures"
SAMPLE_COHORT = FIXTURES / "sample_student_cohort_data.csv"
SAMPLE_REGISTRATIONS = FIXTURES / "sample_registrations_file.csv"
SAMPLE_MARKS = FIXTURES / "sample_marks_file.csv"

HEADER = "first_name,last_name,email,gender,ethnicity,c-score,schedule,ambition\n"
ADA = 'Ada,Lovelace,ada@example.org,1: Woman,"4: White",70,1: Yes,2: Meet workload\n'
GRACE = "Grace,Hopper,grace@example.org,1: Woman,4: White,80,2: No,1: Exceed workload\n"


def upload(text: str) -> SimpleUploadedFile:
    # Create an uploaded CSV file containing the given text.
    return SimpleUploadedFile("cohort.csv", text.encode("utf-8"), "text/csv")


def sample_cohort() -> SimpleUploadedFile:
    return SimpleUploadedFile("cohort.csv", SAMPLE_COHORT.read_bytes(), "text/csv")


def sample_registrations() -> SimpleUploadedFile:
    return SimpleUploadedFile(
        "registrations.csv", SAMPLE_REGISTRATIONS.read_bytes(), "text/csv"
    )


def sample_marks() -> SimpleUploadedFile:
    return SimpleUploadedFile("marks.csv", SAMPLE_MARKS.read_bytes(), "text/csv")


REGISTRATIONS_HEADER = "first_name,last_name,email,gender\n"
ADA_REGISTERED = "Ada,Lovelace,ada@example.org,1: Woman\n"
GRACE_REGISTERED = "Grace,Hopper,grace@example.org,1: Woman\n"
MARKS_HEADER = "name,email,c-score\n"
ADA_MARK = '"Lovelace, Ada",ada@example.org,70\n'
GRACE_MARK = '"Hopper, Grace",grace@example.org,80\n'


class ReadSampleCohortTest(SimpleTestCase):
    def setUp(self):
        self.cohort = read_cohort(sample_cohort())

    def test_sample_file_is_valid(self):
        self.assertTrue(self.cohort.is_valid)
        self.assertEqual(self.cohort.problems, ())

    def test_reads_every_student_once(self):
        emails = [student.email for student in self.cohort.students]
        self.assertEqual(len(emails), 300)
        self.assertEqual(len(set(emails)), 300)

    def test_reads_first_student(self):
        self.assertEqual(
            self.cohort.students[0],
            StudentData(
                first_name="Rahul",
                last_name="Khan",
                email="rahul.khan@students.example",
                gender=2,
                ethnicity=1,
                c_score=57,
                ambition=1,
                schedule=1,
            ),
        )

    def test_reads_codes_with_the_same_counts_as_the_file(self):
        students = self.cohort.students
        self.assertEqual(
            Counter(student.gender for student in students),
            {2: 201, 1: 81, 0: 15, 3: 3},
        )
        self.assertEqual(
            Counter(student.ethnicity for student in students),
            {1: 153, 5: 48, 4: 48, 0: 27, 3: 12, 2: 12},
        )
        self.assertEqual(
            Counter(student.ambition for student in students),
            {2: 255, 1: 39, None: 3, 3: 3},
        )
        self.assertEqual(
            Counter(student.schedule for student in students), {1: 297, 2: 3}
        )


class ReadCohortTest(SimpleTestCase):
    def test_reads_students_in_file_order(self):
        cohort = read_cohort(upload(HEADER + ADA + GRACE))
        self.assertEqual(
            [student.first_name for student in cohort.students], ["Ada", "Grace"]
        )

    def test_reads_file_with_required_columns_only(self):
        cohort = read_cohort(
            upload("first_name,last_name,email\nAda,Lovelace,ada@example.org\n")
        )
        self.assertEqual(
            cohort.students, (StudentData("Ada", "Lovelace", "ada@example.org"),)
        )

    def test_reads_blank_optional_values_as_not_provided(self):
        cohort = read_cohort(upload(HEADER + "Ada,Lovelace,ada@example.org,,,,,\n"))
        self.assertEqual(
            cohort.students, (StudentData("Ada", "Lovelace", "ada@example.org"),)
        )

    def test_reads_columns_in_any_order_and_spelling(self):
        text = "Email,C Score,Last_Name,First Name\nada@example.org,70,Lovelace,Ada\n"
        student = read_cohort(upload(text)).students[0]
        self.assertEqual((student.first_name, student.c_score), ("Ada", 70))

    def test_ignores_columns_it_does_not_use(self):
        text = (
            "first_name,last_name,email,programme\nAda,Lovelace,ada@example.org,BSc\n"
        )
        self.assertTrue(read_cohort(upload(text)).is_valid)


class ReadInvalidCohortTest(SimpleTestCase):
    def test_rejects_whole_file_when_one_row_is_invalid(self):
        cohort = read_cohort(upload(HEADER + ADA + GRACE.replace("80", "180")))
        self.assertFalse(cohort.is_valid)
        self.assertEqual(cohort.students, ())

    def test_reports_every_problem_in_line_order(self):
        text = (
            HEADER
            + ADA.replace("1: Woman", "7")
            + GRACE.replace("Grace", "G" * 101, 1)
            + ADA
        )
        problems = read_cohort(upload(text)).problems
        self.assertEqual([problem.line_number for problem in problems], [2, 3, 4])
        self.assertEqual(
            [problem.column for problem in problems], ["gender", "first_name", "email"]
        )

    def test_reports_file_that_cannot_be_read(self):
        cohort = read_cohort(upload(""))
        self.assertEqual(
            [str(problem) for problem in cohort.problems], ["The file is empty."]
        )

    def test_reports_missing_columns_and_row_problems_together(self):
        cohort = read_cohort(upload("first_name,last_name,gender\nAda,Lovelace,9\n"))
        self.assertEqual(len(cohort.problems), 2)
        self.assertIsNone(cohort.problems[0].line_number)
        self.assertEqual(cohort.problems[1].column, "gender")

    def test_reports_file_without_students(self):
        cohort = read_cohort(upload(HEADER))
        self.assertIn("no students", cohort.problems[0].message)

    def test_reports_values_too_long_to_store(self):
        email = "a" * 250 + "@example.org"
        cohort = read_cohort(upload(HEADER + ADA.replace("ada@example.org", email)))
        self.assertEqual(len(cohort.problems), 1)
        self.assertIn("more than the limit of", cohort.problems[0].message)

    def test_accepts_values_at_storage_limit(self):
        cohort = read_cohort(upload(HEADER + ADA.replace("Ada", "A" * 100, 1)))
        self.assertTrue(cohort.is_valid)

    def test_does_not_check_lengths_of_row_with_wrong_number_of_values(self):
        cohort = read_cohort(upload(HEADER + "A" * 200 + ",Lovelace\n"))
        self.assertEqual(len(cohort.problems), 1)
        self.assertIn("has 2 values", cohort.problems[0].message)


class ImportCohortTest(TestCase):
    def setUp(self):
        self.project = Project.objects.create(name="SEG", owner=create_user())

    def test_saves_every_student_in_sample_file(self):
        cohort = import_cohort(self.project, sample_cohort())
        self.assertTrue(cohort.is_valid)
        self.assertEqual(self.project.students.count(), 300)

    def test_saves_student_values(self):
        import_cohort(self.project, upload(HEADER + ADA))
        student = self.project.students.get()
        self.assertEqual(
            (
                student.first_name,
                student.last_name,
                student.email,
                student.gender,
                student.ethnicity,
                student.c_score,
                student.ambition,
                student.schedule,
                student.team,
            ),
            ("Ada", "Lovelace", "ada@example.org", 1, 4, 70, 2, 1, None),
        )

    def test_saves_blank_optional_values_as_not_provided(self):
        import_cohort(
            self.project,
            upload("first_name,last_name,email\nAda,Lovelace,ada@example.org\n"),
        )
        student = self.project.students.get()
        self.assertEqual(
            (
                student.gender,
                student.ethnicity,
                student.c_score,
                student.ambition,
                student.schedule,
            ),
            (0, 0, None, None, None),
        )

    def test_replaces_existing_students_and_teams(self):
        team = Team.objects.create(project=self.project, name="Team 1")
        Student.objects.create(
            project=self.project,
            team=team,
            first_name="Old",
            last_name="Student",
            email="old@example.org",
        )
        import_cohort(self.project, upload(HEADER + ADA + GRACE))
        self.assertEqual(
            sorted(self.project.students.values_list("first_name", flat=True)),
            ["Ada", "Grace"],
        )
        self.assertFalse(self.project.teams.exists())

    def test_leaves_other_projects_unchanged(self):
        other = Project.objects.create(name="Other", owner=self.project.owner)
        import_cohort(other, upload(HEADER + ADA))
        Team.objects.create(project=other, name="Team 1")
        import_cohort(self.project, upload(HEADER + GRACE))
        self.assertEqual(other.students.get().first_name, "Ada")
        self.assertTrue(other.teams.exists())

    def test_allows_same_email_in_different_projects(self):
        other = Project.objects.create(name="Other", owner=self.project.owner)
        import_cohort(other, upload(HEADER + ADA))
        cohort = import_cohort(self.project, upload(HEADER + ADA))
        self.assertTrue(cohort.is_valid)
        self.assertEqual(Student.objects.filter(email="ada@example.org").count(), 2)

    def test_invalid_file_leaves_project_unchanged(self):
        import_cohort(self.project, upload(HEADER + ADA))
        cohort = import_cohort(self.project, upload(HEADER + GRACE + GRACE))
        self.assertFalse(cohort.is_valid)
        self.assertEqual(self.project.students.get().first_name, "Ada")


class SaveCohortTest(TestCase):
    def setUp(self):
        self.project = Project.objects.create(name="SEG", owner=create_user())

    def test_failure_part_way_leaves_project_unchanged(self):
        save_cohort(self.project, (StudentData("Ada", "Lovelace", "ada@example.org"),))
        with mock.patch.object(
            Student.objects, "bulk_create", side_effect=RuntimeError
        ):
            with self.assertRaises(RuntimeError):
                save_cohort(
                    self.project, (StudentData("Grace", "Hopper", "g@example.org"),)
                )
        self.assertEqual(self.project.students.get().first_name, "Ada")


class ReadSampleRegistrationsAndMarksTest(SimpleTestCase):
    def setUp(self):
        self.cohort = read_cohort(sample_registrations(), sample_marks())

    def test_sample_files_are_valid(self):
        self.assertEqual(self.cohort.problems, ())
        self.assertEqual(self.cohort.notices, ())

    def test_gives_the_same_students_as_the_combined_sample_file(self):
        self.assertEqual(self.cohort.students, read_cohort(sample_cohort()).students)


class ReadRegistrationsAndMarksTest(SimpleTestCase):
    def read(self, registrations: str, marks: str):
        return read_cohort(upload(registrations), upload(marks))

    def test_takes_c_scores_from_marks_file(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED + GRACE_REGISTERED,
            MARKS_HEADER + GRACE_MARK + ADA_MARK,
        )
        self.assertEqual(
            [(student.first_name, student.c_score) for student in cohort.students],
            [("Ada", 70), ("Grace", 80)],
        )

    def test_takes_names_and_details_from_student_file(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED,
            MARKS_HEADER + '"Byron, Augusta Ada",ada@example.org,70\n',
        )
        self.assertEqual(
            cohort.students,
            (StudentData("Ada", "Lovelace", "ada@example.org", gender=1, c_score=70),),
        )

    def test_matches_emails_ignoring_case(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED,
            MARKS_HEADER + "Ada,ADA@Example.org,70\n",
        )
        self.assertEqual(cohort.students[0].c_score, 70)
        self.assertEqual(cohort.students[0].email, "ada@example.org")

    def test_accepts_marks_file_without_name_column(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED, "email,c-score\nada@example.org,70\n"
        )
        self.assertTrue(cohort.is_valid)

    def test_without_marks_file_reads_student_file_alone(self):
        cohort = read_cohort(upload(REGISTRATIONS_HEADER + ADA_REGISTERED))
        self.assertEqual(cohort.students[0].c_score, None)
        self.assertEqual(cohort.notices, ())


class MismatchedRegistrationsAndMarksTest(SimpleTestCase):
    def read(self, registrations: str, marks: str):
        return read_cohort(upload(registrations), upload(marks))

    def test_rejects_students_without_a_mark_listing_each_one(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED + GRACE_REGISTERED,
            MARKS_HEADER,
        )
        self.assertFalse(cohort.is_valid)
        self.assertEqual(cohort.students, ())
        self.assertEqual(
            [str(problem) for problem in cohort.problems],
            [
                "Student file, line 2: Ada Lovelace (ada@example.org) has no C-score "
                "in the marks file. Add their C-score to the marks file.",
                "Student file, line 3: Grace Hopper (grace@example.org) has no "
                "C-score in the marks file. Add their C-score to the marks file.",
            ],
        )

    def test_rejects_when_only_some_students_lack_a_mark(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED + GRACE_REGISTERED,
            MARKS_HEADER + ADA_MARK,
        )
        self.assertEqual([problem.line_number for problem in cohort.problems], [3])

    def test_leaves_out_unregistered_students_with_a_notice(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED,
            MARKS_HEADER
            + GRACE_MARK
            + ADA_MARK
            + '"Turing, Alan",alan@example.org,90\n',
        )
        self.assertTrue(cohort.is_valid)
        self.assertEqual([student.first_name for student in cohort.students], ["Ada"])
        self.assertEqual(
            cohort.notices,
            (
                "2 students are in the marks file but not in the student file, so "
                "they will not be allocated to a team: grace@example.org, "
                "alan@example.org.",
            ),
        )

    def test_notice_for_one_unregistered_student(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED, MARKS_HEADER + ADA_MARK + GRACE_MARK
        )
        self.assertTrue(cohort.notices[0].startswith("1 student is in the marks file"))

    def test_mismatches_in_sample_files(self):
        registrations = SAMPLE_REGISTRATIONS.read_text("utf-8").splitlines(True)
        marks = SAMPLE_MARKS.read_text("utf-8").splitlines(True)
        cohort = self.read(
            "".join(registrations[:11]), "".join(marks[:1] + marks[6:21])
        )
        self.assertEqual(
            [problem.line_number for problem in cohort.problems], [2, 3, 4, 5, 6]
        )


class InvalidRegistrationsAndMarksTest(SimpleTestCase):
    def read(self, registrations: str, marks: str):
        return read_cohort(upload(registrations), upload(marks))

    def test_rejects_c_scores_in_both_files(self):
        cohort = self.read(HEADER + ADA, MARKS_HEADER + ADA_MARK)
        self.assertEqual(len(cohort.problems), 1)
        self.assertEqual(cohort.problems[0].file, "Student file")
        self.assertIn('has a "c-score" column', cohort.problems[0].message)

    def test_labels_problems_in_marks_file(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED,
            MARKS_HEADER + '"Lovelace, Ada",ada@example.org,170\n',
        )
        self.assertEqual(
            [str(problem) for problem in cohort.problems],
            [
                "Marks file, line 2, c-score: 170 is not a valid C-score. It must be "
                "a whole number from 0 to 100."
            ],
        )

    def test_reports_problems_in_both_files_student_file_first(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED.replace("1: Woman", "7"),
            MARKS_HEADER + ADA_MARK + ADA_MARK,
        )
        self.assertEqual(
            [(problem.file, problem.line_number) for problem in cohort.problems],
            [("Student file", 2), ("Marks file", 3)],
        )

    def test_does_not_match_students_when_a_file_has_problems(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED + GRACE_REGISTERED,
            MARKS_HEADER + '"Lovelace, Ada",ada@example.org,\n',
        )
        self.assertEqual(len(cohort.problems), 1)
        self.assertEqual(cohort.problems[0].file, "Marks file")

    def test_reports_marks_file_missing_columns(self):
        cohort = self.read(
            REGISTRATIONS_HEADER + ADA_REGISTERED, "name,email\nAda,ada@example.org\n"
        )
        self.assertIn('"c-score" is missing', cohort.problems[0].message)

    def test_reports_marks_file_that_cannot_be_read(self):
        cohort = self.read(REGISTRATIONS_HEADER + ADA_REGISTERED, "")
        self.assertEqual(
            [str(problem) for problem in cohort.problems],
            ["Marks file: The file is empty."],
        )

    def test_reports_student_file_that_cannot_be_read(self):
        cohort = self.read("", MARKS_HEADER + ADA_MARK)
        self.assertEqual(
            [str(problem) for problem in cohort.problems],
            ["Student file: The file is empty."],
        )

    def test_does_not_label_problems_when_only_one_file_is_uploaded(self):
        cohort = read_cohort(upload(""))
        self.assertIsNone(cohort.problems[0].file)


class ImportRegistrationsAndMarksTest(TestCase):
    def setUp(self):
        self.project = Project.objects.create(name="SEG", owner=create_user())

    def test_saves_sample_students_with_c_scores(self):
        cohort = import_cohort(self.project, sample_registrations(), sample_marks())
        self.assertTrue(cohort.is_valid)
        self.assertEqual(self.project.students.count(), 300)
        self.assertFalse(self.project.students.filter(c_score=None).exists())
        self.assertEqual(
            self.project.students.get(email="rahul.khan@students.example").c_score, 57
        )

    def test_does_not_save_unregistered_students(self):
        import_cohort(
            self.project,
            upload(REGISTRATIONS_HEADER + ADA_REGISTERED),
            upload(MARKS_HEADER + ADA_MARK + GRACE_MARK),
        )
        self.assertEqual(
            list(self.project.students.values_list("email", flat=True)),
            ["ada@example.org"],
        )

    def test_missing_marks_leave_project_unchanged(self):
        import_cohort(self.project, upload(HEADER + GRACE))
        cohort = import_cohort(
            self.project,
            upload(REGISTRATIONS_HEADER + ADA_REGISTERED + GRACE_REGISTERED),
            upload(MARKS_HEADER + ADA_MARK),
        )
        self.assertFalse(cohort.is_valid)
        self.assertEqual(self.project.students.get().first_name, "Grace")