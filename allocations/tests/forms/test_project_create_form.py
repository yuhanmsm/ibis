"""Tests of the form for creating a project from CSV files."""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from allocations.forms import ProjectCreateForm

STUDENTS = "first_name,last_name,email\nAda,Lovelace,ada@example.org\n"
MARKS = "name,email,c-score\n\"Lovelace, Ada\",ada@example.org,70\n"


def upload(name: str, text: str = STUDENTS) -> SimpleUploadedFile:
    # Create an uploaded file with the given name and text
    return SimpleUploadedFile(name, text.encode("utf-8"), "text/csv")


class ProjectCreateFormTestCase(TestCase):
    def make_form(self, name="SEG 2026", student_file=None, marks_file=None):
        files = {}
        if student_file is not None:
            files["student_file"] = student_file
        if marks_file is not None:
            files["marks_file"] = marks_file
        return ProjectCreateForm(data={"name": name}, files=files)

    def test_valid_with_student_file_only(self):
        form = self.make_form(student_file=upload("students.csv"))
        self.assertTrue(form.is_valid())
        self.assertIsNone(form.cleaned_data["marks_file"])

    def test_valid_with_student_and_marks_files(self):
        form = self.make_form(
            student_file=upload("students.csv"), marks_file=upload("marks.csv", MARKS)
        )
        self.assertTrue(form.is_valid())

    def test_has_the_expected_fields(self):
        self.assertEqual(
            list(ProjectCreateForm().fields), ["name", "student_file", "marks_file"]
        )

    def test_name_is_required(self):
        form = self.make_form(name="", student_file=upload("students.csv"))
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_name_may_have_50_characters(self):
        form = self.make_form(name="x" * 50, student_file=upload("students.csv"))
        self.assertTrue(form.is_valid())

    def test_name_must_not_exceed_50_characters(self):
        form = self.make_form(name="x" * 51, student_file=upload("students.csv"))
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_student_file_is_required(self):
        form = self.make_form()
        self.assertFalse(form.is_valid())
        self.assertIn("student_file", form.errors)

    def test_student_file_must_be_a_csv_file(self):
        form = self.make_form(student_file=upload("students.txt"))
        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors["student_file"],
            ['"students.txt" is not a CSV file. Choose a file ending in .csv.'],
        )

    def test_csv_extension_may_be_in_capitals(self):
        form = self.make_form(student_file=upload("STUDENTS.CSV"))
        self.assertTrue(form.is_valid())

    def test_marks_file_must_be_a_csv_file(self):
        form = self.make_form(
            student_file=upload("students.csv"), marks_file=upload("marks.xlsx", MARKS)
        )
        self.assertFalse(form.is_valid())
        self.assertIn("marks_file", form.errors)
        self.assertNotIn("student_file", form.errors)

    def test_empty_file_is_rejected(self):
        form = self.make_form(student_file=upload("students.csv", ""))
        self.assertFalse(form.is_valid())
        self.assertIn("student_file", form.errors)

    def test_file_inputs_suggest_csv_files(self):
        form = ProjectCreateForm()
        self.assertEqual(form.fields["student_file"].widget.attrs["accept"], ".csv")
        self.assertEqual(form.fields["marks_file"].widget.attrs["accept"], ".csv")

    def test_inputs_have_bootstrap_class(self):
        form = ProjectCreateForm()
        for field in form.fields.values():
            self.assertEqual(field.widget.attrs["class"], "form-control")