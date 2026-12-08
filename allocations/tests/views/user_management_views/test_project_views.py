"""Tests of the views in allocations/views/project_views.py."""

from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape

from allocations.models import Project, Student
from allocations.tests.helpers import (
    PASSWORD,
    create_user,
    log_in_url_for,
    messages_in,
)

FIXTURES = Path(__file__).parent.parent / "fixtures"

STUDENT_HEADER = "first_name,last_name,email,gender\n"
ADA = "Ada,Lovelace,ada@example.org,1: Woman\n"
GRACE = "Grace,Hopper,grace@example.org,1: Woman\n"
MARKS_HEADER = "name,email,c-score\n"
ADA_MARK = '"Lovelace, Ada",ada@example.org,70\n'
GRACE_MARK = '"Hopper, Grace",grace@example.org,80\n'
ALAN_MARK = '"Turing, Alan",alan@example.org,90\n'


def upload(text: str, name: str = "students.csv") -> SimpleUploadedFile:
    # Create an uploaded CSV file containing the given text
    return SimpleUploadedFile(name, text.encode("utf-8"), "text/csv")


def fixture(file_name: str) -> SimpleUploadedFile:
    # Upload one of the sample files supplied with the assignment
    return SimpleUploadedFile(file_name, (FIXTURES / file_name).read_bytes(), "text/csv")


class ProjectCreateViewTestCase(TestCase):
    """Tests of the view that creates a project from CSV files."""

    def setUp(self):
        self.user = create_user()
        self.url = reverse("project_create")

    def log_in(self):
        self.client.login(username=self.user.username, password=PASSWORD)

    def post(self, student_text, marks_text=None, name="SEG 2026", follow=False):
        data = {"name": name, "student_file": upload(student_text)}
        if marks_text is not None:
            data["marks_file"] = upload(marks_text, "marks.csv")
        return self.client.post(self.url, data, follow=follow)

    def test_project_create_url(self):
        self.assertEqual(self.url, "/dashboard/new/")

    def test_get_redirects_when_not_logged_in(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, log_in_url_for(self.url))

    def test_post_redirects_and_creates_nothing_when_not_logged_in(self):
        response = self.post(STUDENT_HEADER + ADA)
        self.assertRedirects(response, log_in_url_for(self.url))
        self.assertEqual(Project.objects.count(), 0)

    def test_get_shows_empty_form(self):
        self.log_in()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "project_create.html")
        self.assertFalse(response.context["form"].is_bound)
        self.assertEqual(response.context["problems"], ())
        self.assertContains(response, 'enctype="multipart/form-data"')

    def test_valid_student_file_creates_project_owned_by_user(self):
        self.log_in()
        self.post(STUDENT_HEADER + ADA + GRACE)
        project = Project.objects.get()
        self.assertEqual(project.name, "SEG 2026")
        self.assertEqual(project.owner, self.user)
        self.assertEqual(
            [student.email for student in project.students.order_by("id")],
            ["ada@example.org", "grace@example.org"],
        )

    def test_valid_upload_redirects_to_policies_with_message(self):
        self.log_in()
        response = self.post(STUDENT_HEADER + ADA + GRACE, follow=True)
        project = Project.objects.get()
        self.assertRedirects(
            response, reverse("policies", kwargs={"project_id": project.id})
        )
        self.assertEqual(
            messages_in(response), ["2 students imported into SEG 2026."]
        )

    def test_message_for_a_single_student(self):
        self.log_in()
        response = self.post(STUDENT_HEADER + ADA, follow=True)
        self.assertEqual(messages_in(response), ["1 student imported into SEG 2026."])

    def test_marks_file_adds_c_scores(self):
        self.log_in()
        self.post(STUDENT_HEADER + ADA + GRACE, MARKS_HEADER + GRACE_MARK + ADA_MARK)
        self.assertEqual(Student.objects.get(email="ada@example.org").c_score, 70)
        self.assertEqual(Student.objects.get(email="grace@example.org").c_score, 80)

    def test_unregistered_students_in_marks_file_give_a_warning(self):
        self.log_in()
        response = self.post(
            STUDENT_HEADER + ADA, MARKS_HEADER + ADA_MARK + ALAN_MARK, follow=True
        )
        self.assertEqual(Student.objects.count(), 1)
        warnings = [
            str(message)
            for message in response.context["messages"]
            if message.level_tag == "warning"
        ]
        self.assertEqual(len(warnings), 1)
        self.assertIn("alan@example.org", warnings[0])

    def test_file_with_problems_creates_nothing_and_lists_problems(self):
        self.log_in()
        response = self.post(STUDENT_HEADER + ADA + "Bob,,not-an-email,7\n")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "project_create.html")
        self.assertEqual(Project.objects.count(), 0)
        self.assertEqual(Student.objects.count(), 0)
        problems = response.context["problems"]
        self.assertGreaterEqual(len(problems), 3)
        self.assertTrue(all(problem.line_number == 3 for problem in problems))
        self.assertContains(response, f"{len(problems)} problems found.")
        for problem in problems:
            self.assertContains(response, escape(problem.message))

    def test_name_is_kept_when_files_have_problems(self):
        self.log_in()
        response = self.post("first_name,email\n", name="My project")
        self.assertEqual(response.context["form"]["name"].value(), "My project")
        self.assertContains(response, 'value="My project"')

    def test_file_column_is_only_shown_for_two_files(self):
        self.log_in()
        one_file = self.post("first_name,email\n")
        self.assertFalse(one_file.context["show_file_column"])
        self.assertNotContains(one_file, "<th>File</th>")

        two_files = self.post(STUDENT_HEADER + ADA + GRACE, MARKS_HEADER + ADA_MARK)
        self.assertTrue(two_files.context["show_file_column"])
        self.assertContains(two_files, "<th>File</th>")
        self.assertEqual(Project.objects.count(), 0)

    def test_file_that_is_not_text_is_reported_without_crashing(self):
        self.log_in()
        response = self.client.post(
            self.url,
            {
                "name": "SEG 2026",
                "student_file": SimpleUploadedFile("students.csv", b"\xff\xfe\x00\x81"),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["problems"]), 1)
        self.assertEqual(Project.objects.count(), 0)

    def test_form_errors_create_nothing(self):
        self.log_in()
        response = self.client.post(
            self.url,
            {"name": "", "student_file": upload(STUDENT_HEADER + ADA, "students.txt")},
        )
        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertIn("name", form.errors)
        self.assertIn("student_file", form.errors)
        self.assertEqual(response.context["problems"], ())
        self.assertEqual(Project.objects.count(), 0)

    def test_imports_sample_cohort_file(self):
        self.log_in()
        self.client.post(
            self.url,
            {"name": "SEG", "student_file": fixture("sample_student_cohort_data.csv")},
        )
        self.assertEqual(Project.objects.get().students.count(), 300)

    def test_imports_sample_registrations_and_marks_files(self):
        self.log_in()
        self.client.post(
            self.url,
            {
                "name": "SEG",
                "student_file": fixture("sample_registrations_file.csv"),
                "marks_file": fixture("sample_marks_file.csv"),
            },
        )
        students = Project.objects.get().students
        self.assertEqual(students.count(), 300)
        self.assertFalse(students.filter(c_score=None).exists())