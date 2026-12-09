"""Tests of the views in allocations/views/project_views.py."""

from datetime import timedelta
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from allocations.models import Project, ProjectPolicyConfig, Student, Team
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


class DashboardViewTestCase(TestCase):
    """Tests of the dashboard, which shows the menu of the user's projects."""

    def setUp(self):
        self.user = create_user()
        self.url = reverse("dashboard")

    def add_project(
        self, name, owner=None, students=0, teams=0, unassigned=0, days_ago=0
    ):
        # Create a project with the given number of students and teams. If it
        # has teams, students are shared between them, except for the last
        # `unassigned` students, who are left out of every team
        project = Project.objects.create(name=name, owner=owner or self.user)
        Project.objects.filter(id=project.id).update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )
        project.refresh_from_db()
        team_list = [
            Team.objects.create(project=project, name=f"Team {number + 1}")
            for number in range(teams)
        ]
        for number in range(students):
            in_a_team = team_list and number < students - unassigned
            Student.objects.create(
                project=project,
                team=team_list[number % teams] if in_a_team else None,
                first_name="Student",
                last_name=str(number),
                email=f"student{number}@example.org",
            )
        return project

    def get_dashboard(self):
        self.client.force_login(self.user)
        return self.client.get(self.url)

    def test_dashboard_url(self):
        self.assertEqual(self.url, "/dashboard/")

    def test_dashboard_requires_log_in(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, log_in_url_for(self.url))

    def test_get_dashboard(self):
        response = self.get_dashboard()
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard.html")

    def test_dashboard_greets_user(self):
        response = self.get_dashboard()
        self.assertContains(response, "Welcome, John")
        self.assertContains(response, "johndoe")

    def test_links_to_new_project_page(self):
        response = self.get_dashboard()
        self.assertContains(response, f'href="{reverse("project_create")}"')

    def test_shows_message_when_user_has_no_projects(self):
        self.add_project("Someone else's", owner=create_user("janedoe"))
        response = self.get_dashboard()
        self.assertContains(response, "You have no projects yet.")
        self.assertNotContains(response, "<table")

    def test_shows_only_the_users_own_projects(self):
        self.add_project("Mine")
        self.add_project("Theirs", owner=create_user("janedoe"))
        response = self.get_dashboard()
        self.assertEqual(
            [project.name for project in response.context["projects"]], ["Mine"]
        )
        self.assertContains(response, "Mine")
        self.assertNotContains(response, "Theirs")

    def test_lists_newest_projects_first(self):
        self.add_project("Middle", days_ago=5)
        self.add_project("Newest", days_ago=0)
        self.add_project("Oldest", days_ago=10)
        response = self.get_dashboard()
        self.assertEqual(
            [project.name for project in response.context["projects"]],
            ["Newest", "Middle", "Oldest"],
        )

    def test_shows_creation_date(self):
        project = self.add_project("SEG")
        response = self.get_dashboard()
        created = project.created_at
        self.assertContains(response, f"{created.day} {created:%b %Y}")

    def test_counts_students_without_counting_teams_twice(self):
        # Counting students and teams together joins both, which could
        # multiply the counts if they were not counted distinctly
        self.add_project("SEG", students=3, teams=2)
        project = self.get_dashboard().context["projects"][0]
        self.assertEqual(project.student_count, 3)
        self.assertEqual(project.team_count, 2)

    def test_project_with_teams_is_allocated(self):
        self.add_project("SEG", students=3, teams=1)
        response = self.get_dashboard()
        self.assertContains(response, "Allocated")
        self.assertNotContains(response, "Not allocated yet")

    def test_project_without_teams_is_not_allocated_yet(self):
        self.add_project("SEG", students=3)
        response = self.get_dashboard()
        self.assertContains(response, "Not allocated yet")

    def test_project_with_a_student_outside_the_teams_is_incomplete(self):
        self.add_project("SEG", students=3, teams=1, unassigned=1)
        response = self.get_dashboard()
        self.assertContains(response, "Incomplete allocation")
        # "Allocated" only appears with a capital A when a project is allocated
        self.assertNotContains(response, "Allocated")

    def test_counts_students_outside_the_teams(self):
        self.add_project("SEG", students=5, teams=2, unassigned=2)
        project = self.get_dashboard().context["projects"][0]
        self.assertEqual(project.student_count, 5)
        self.assertEqual(project.team_count, 2)
        self.assertEqual(project.unassigned_count, 2)

    def test_links_to_each_projects_policies(self):
        first = self.add_project("First")
        second = self.add_project("Second")
        response = self.get_dashboard()
        for project in (first, second):
            url = reverse("policies", kwargs={"project_id": project.id})
            self.assertContains(response, f'href="{url}"')

    def test_links_to_each_projects_delete_page(self):
        first = self.add_project("First")
        second = self.add_project("Second")
        response = self.get_dashboard()
        for project in (first, second):
            url = reverse("project_delete", kwargs={"project_id": project.id})
            self.assertContains(response, f'href="{url}"')

    def test_links_to_export_only_for_fully_allocated_projects(self):
        allocated = self.add_project("Allocated", students=3, teams=1)
        unallocated = self.add_project("Unallocated", students=3)
        incomplete = self.add_project("Incomplete", students=3, teams=1, unassigned=1)
        response = self.get_dashboard()
        url = reverse("project_export", kwargs={"project_id": allocated.id})
        self.assertContains(response, f'href="{url}"')
        for project in (unallocated, incomplete):
            url = reverse("project_export", kwargs={"project_id": project.id})
            self.assertNotContains(response, f'href="{url}"')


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


class ProjectExportViewTestCase(TestCase):
    """Tests of the view that downloads a project's allocation as a CSV file."""

    def setUp(self):
        self.user = create_user()
        self.project = Project.objects.create(name="SEG 2026", owner=self.user)
        self.url = reverse("project_export", kwargs={"project_id": self.project.id})
        self.project_url = reverse("project_detail", kwargs={"project_id": self.project.id})
        self.team_1 = Team.objects.create(project=self.project, name="Team 1")
        self.team_2 = Team.objects.create(project=self.project, name="Team 2")
        self.ada = self.add_student("Ada", "Lovelace", self.team_2)
        self.grace = self.add_student("Grace", "Hopper", self.team_1)

    def add_student(self, first_name, last_name, team):
        return Student.objects.create(
            project=self.project,
            team=team,
            first_name=first_name,
            last_name=last_name,
            email=f"{first_name.lower()}@example.org",
        )

    def get_export(self, **kwargs):
        self.client.force_login(self.user)
        return self.client.get(self.url, **kwargs)

    def test_export_url(self):
        self.assertEqual(self.url, f"/dashboard/{self.project.id}/export/")

    def test_export_requires_log_in(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, log_in_url_for(self.url))

    def test_project_page_links_to_export_when_every_student_is_in_a_team(self):
        self.client.force_login(self.user)
        response = self.client.get(self.project_url)
        self.assertTrue(response.context["can_export"])
        self.assertContains(response, f'href="{self.url}"')

    def test_project_page_hides_export_when_a_student_is_outside_the_teams(self):
        self.add_student("Alan", "Turing", None)
        self.client.force_login(self.user)
        response = self.client.get(self.project_url)
        self.assertFalse(response.context["can_export"])
        self.assertNotContains(response, f'href="{self.url}"')

    def test_project_page_hides_export_before_any_allocation(self):
        self.project.teams.all().delete()
        self.client.force_login(self.user)
        response = self.client.get(self.project_url)
        self.assertNotContains(response, f'href="{self.url}"')

    def test_downloads_csv_file(self):
        response = self.get_export()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(
            response["Content-Disposition"],
            'attachment; filename="seg-2026-allocation.csv"',
        )

    def test_file_lists_every_student_with_their_team(self):
        response = self.get_export()
        self.assertEqual(
            response.content.decode("utf-8"),
            "first_name,last_name,email,team\r\n"
            "Grace,Hopper,grace@example.org,Team 1\r\n"
            "Ada,Lovelace,ada@example.org,Team 2\r\n",
        )

    def test_file_does_not_start_with_byte_order_mark(self):
        # Matches the sample output, which has no byte order mark
        response = self.get_export()
        self.assertTrue(response.content.startswith(b"first_name,"))

    def test_file_name_falls_back_to_project_id(self):
        self.project.name = "!!!"
        self.project.save()
        response = self.get_export()
        self.assertEqual(
            response["Content-Disposition"],
            f'attachment; filename="project-{self.project.id}-allocation.csv"',
        )

    def test_other_users_project_is_not_found(self):
        self.client.force_login(create_user("janedoe"))
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

    def test_missing_project_is_not_found(self):
        self.client.force_login(self.user)
        url = reverse("project_export", kwargs={"project_id": self.project.id + 1})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_project_without_teams_is_refused(self):
        self.project.teams.all().delete()
        response = self.get_export(follow=True)
        self.assertRedirects(response, self.project_url)
        self.assertEqual(
            messages_in(response),
            ["SEG 2026 can't be exported yet: every student must be in a team."],
        )

    def test_project_without_students_or_teams_is_refused(self):
        # Not possible through the upload page, but there is nothing to export
        self.project.students.all().delete()
        self.project.teams.all().delete()
        response = self.get_export(follow=True)
        self.assertRedirects(response, self.project_url)

    def test_project_with_a_student_outside_the_teams_is_refused(self):
        self.add_student("Alan", "Turing", None)
        response = self.get_export(follow=True)
        self.assertRedirects(response, self.project_url)
        self.assertEqual(
            messages_in(response),
            ["SEG 2026 can't be exported yet: every student must be in a team."],
        )


class ProjectDeleteViewTestCase(TestCase):
    """Tests of the view that deletes one of the user's projects."""

    def setUp(self):
        self.user = create_user()
        self.project = self.add_project("SEG 2026", self.user, students=2)
        self.url = reverse("project_delete", kwargs={"project_id": self.project.id})

    def add_project(self, name, owner, students):
        # Create a project with a team, its policies and the given number of students
        project = Project.objects.create(name=name, owner=owner)
        team = Team.objects.create(project=project, name="Team 1")
        ProjectPolicyConfig.objects.create(project=project)
        for number in range(students):
            Student.objects.create(
                project=project,
                team=team,
                first_name="Student",
                last_name=str(number),
                email=f"student{number}@example.org",
            )
        return project

    def project_exists(self, project):
        return Project.objects.filter(id=project.id).exists()

    def test_project_delete_url(self):
        self.assertEqual(self.url, f"/dashboard/{self.project.id}/delete/")

    def test_delete_requires_log_in(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, log_in_url_for(self.url))

    def test_get_asks_for_confirmation(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "project_confirm_delete.html")
        self.assertEqual(response.context["project"], self.project)
        self.assertContains(response, "delete SEG 2026?")
        self.assertContains(response, "The project's 2 students, and any teams and policies")

    def test_confirmation_counts_a_single_student(self):
        self.project.students.first().delete()
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertContains(response, "The project's 1 student, and any teams and policies")

    def test_get_does_not_delete_project(self):
        self.client.force_login(self.user)
        self.client.get(self.url)
        self.assertTrue(self.project_exists(self.project))

    def test_confirmation_page_posts_to_delete_url_and_can_be_cancelled(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertContains(response, f'<form method="post" action="{self.url}">')
        self.assertContains(response, f'href="{reverse("dashboard")}"')

    def test_post_deletes_project(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, follow=True)
        self.assertRedirects(response, reverse("dashboard"))
        self.assertIn("SEG 2026 has been deleted.", messages_in(response))
        self.assertFalse(self.project_exists(self.project))

    def test_post_deletes_projects_students_teams_and_policies(self):
        self.client.force_login(self.user)
        self.client.post(self.url)
        self.assertFalse(Student.objects.filter(project_id=self.project.id).exists())
        self.assertFalse(Team.objects.filter(project_id=self.project.id).exists())
        self.assertFalse(
            ProjectPolicyConfig.objects.filter(project_id=self.project.id).exists()
        )

    def test_post_only_deletes_one_project(self):
        other = self.add_project("Other", self.user, students=3)
        self.client.force_login(self.user)
        self.client.post(self.url)
        self.assertTrue(self.project_exists(other))
        self.assertEqual(other.students.count(), 3)
        self.assertEqual(other.teams.count(), 1)

    def test_other_users_project_is_not_found_or_deleted(self):
        self.client.force_login(create_user("janedoe"))
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url).status_code, 404)
        self.assertTrue(self.project_exists(self.project))

    def test_missing_project_is_not_found(self):
        self.client.force_login(self.user)
        url = reverse("project_delete", kwargs={"project_id": self.project.id + 1})
        self.assertEqual(self.client.post(url).status_code, 404)
