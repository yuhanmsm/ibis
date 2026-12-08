import csv
import io
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import TestCase

from allocations.models import Project, Student, Team
from allocations.services.csv_export import (
    EXPORT_COLUMNS,
    allocation_rows,
    write_allocation_csv,
)
from allocations.services.csv_import import import_cohort
from allocations.tests.helpers import create_user

FIXTURES = Path(__file__).parent.parent / "fixtures"
SAMPLE_COHORT = FIXTURES / "sample_student_cohort_data.csv"
SAMPLE_ALLOCATION = FIXTURES / "sample_allocation_data.csv"


def exported_rows(project: Project) -> list[list[str]]:
    # Export a project and read the CSV back, header first.
    output = io.StringIO()
    write_allocation_csv(project, output)
    return list(csv.reader(io.StringIO(output.getvalue())))


class CsvExportTestCase(TestCase):
    def setUp(self):
        self.project = Project.objects.create(name="SEG", owner=create_user())

    def add_team(self, name: str, project: Project | None = None) -> Team:
        return Team.objects.create(project=project or self.project, name=name)

    def add_student(
        self,
        first_name: str,
        last_name: str = "Student",
        team: Team | None = None,
        project: Project | None = None,
    ) -> Student:
        return Student.objects.create(
            project=project or self.project,
            team=team,
            first_name=first_name,
            last_name=last_name,
            email=f"{first_name}.{last_name}@example.org".lower(),
        )


class WriteAllocationCsvTest(CsvExportTestCase):
    def test_writes_exactly_the_required_columns(self):
        self.assertEqual(exported_rows(self.project)[0], list(EXPORT_COLUMNS))
        self.assertEqual(EXPORT_COLUMNS, ("first_name", "last_name", "email", "team"))

    def test_writes_only_header_for_project_without_students(self):
        self.assertEqual(exported_rows(self.project), [list(EXPORT_COLUMNS)])

    def test_writes_each_student_with_their_team(self):
        team = self.add_team("Team 1")
        self.add_student("Ada", "Lovelace", team)
        self.assertEqual(
            exported_rows(self.project)[1:],
            [["Ada", "Lovelace", "ada.lovelace@example.org", "Team 1"]],
        )

    def test_quotes_values_containing_commas_and_quotation_marks(self):
        team = self.add_team('Team "A", the first')
        self.add_student("Ada, Countess", 'Lovelace "AL"', team)
        output = io.StringIO()
        write_allocation_csv(self.project, output)
        self.assertIn('"Ada, Countess","Lovelace ""AL"""', output.getvalue())
        self.assertEqual(exported_rows(self.project)[1][3], 'Team "A", the first')

    def test_keeps_accented_and_non_latin_names(self):
        self.add_student("Zoë", "Ŝtraße", self.add_team("Équipe 1"))
        self.add_student("美咲", "山田", self.add_team("Team 2"))
        names = [row[:2] for row in exported_rows(self.project)[1:]]
        self.assertEqual(names, [["Zoë", "Ŝtraße"], ["美咲", "山田"]])

    def test_ends_every_row_with_crlf(self):
        self.add_student("Ada", "Lovelace", self.add_team("Team 1"))
        output = io.StringIO(newline="")
        write_allocation_csv(self.project, output)
        self.assertEqual(
            output.getvalue(),
            "first_name,last_name,email,team\r\n"
            "Ada,Lovelace,ada.lovelace@example.org,Team 1\r\n",
        )

    def test_writes_to_http_response(self):
        self.add_student("Ada", "Lovelace", self.add_team("Team 1"))
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        write_allocation_csv(self.project, response)
        self.assertEqual(
            response.content.decode("utf-8").splitlines(),
            [
                "first_name,last_name,email,team",
                "Ada,Lovelace,ada.lovelace@example.org,Team 1",
            ],
        )


class AllocationRowsTest(CsvExportTestCase):
    def test_orders_teams_by_creation_not_by_name(self):
        teams = [self.add_team(f"Team {number}") for number in (1, 2, 10)]
        for team in reversed(teams):
            self.add_student("Member", team.name.replace(" ", ""), team)
        self.assertEqual(
            [row[3] for row in allocation_rows(self.project)],
            ["Team 1", "Team 2", "Team 10"],
        )

    def test_keeps_order_of_upload_within_a_team(self):
        team = self.add_team("Team 1")
        self.add_student("Grace", "Hopper", team)
        self.add_student("Ada", "Lovelace", team)
        self.add_student("Alan", "Hopper", team)
        self.assertEqual(
            [row[:2] for row in allocation_rows(self.project)],
            [("Grace", "Hopper"), ("Ada", "Lovelace"), ("Alan", "Hopper")],
        )

    def test_includes_students_without_team_last_with_empty_team(self):
        self.add_student("Unplaced", "Aardvark")
        self.add_student("Ada", "Lovelace", self.add_team("Team 1"))
        rows = allocation_rows(self.project)
        self.assertEqual(
            rows[-1], ("Unplaced", "Aardvark", "unplaced.aardvark@example.org", "")
        )
        self.assertEqual(len(rows), 2)

    def test_includes_only_students_of_the_project(self):
        other = Project.objects.create(name="Other", owner=self.project.owner)
        self.add_student("Grace", "Hopper", self.add_team("Team 1", other), other)
        self.add_student("Ada", "Lovelace", self.add_team("Team 1"))
        self.assertEqual([row[0] for row in allocation_rows(self.project)], ["Ada"])


class ExportImportedCohortTest(TestCase):
    # Export the sample cohort after putting its students into teams.

    def setUp(self):
        self.project = Project.objects.create(name="SEG", owner=create_user())
        cohort_file = SimpleUploadedFile("cohort.csv", SAMPLE_COHORT.read_bytes())
        self.assertTrue(import_cohort(self.project, cohort_file).is_valid)
        teams = [
            Team.objects.create(project=self.project, name=f"Team {number}")
            for number in range(1, 61)
        ]
        for index, student in enumerate(self.project.students.order_by("id")):
            student.team = teams[index % len(teams)]
            student.save()
        header, *self.rows = exported_rows(self.project)
        self.assertEqual(header, list(EXPORT_COLUMNS))

    def test_exports_every_student_exactly_once(self):
        emails = [row[2] for row in self.rows]
        self.assertEqual(len(emails), 300)
        self.assertEqual(
            sorted(emails),
            sorted(self.project.students.values_list("email", flat=True)),
        )

    def test_exports_each_student_with_their_saved_team(self):
        saved = {
            student.email: (student.first_name, student.last_name, student.team.name)
            for student in self.project.students.select_related("team")
        }
        for first_name, last_name, email, team in self.rows:
            self.assertEqual((first_name, last_name, team), saved[email])

    def test_keeps_order_of_sample_file_within_each_team(self):
        file_order = [
            row["email"]
            for row in csv.DictReader(io.StringIO(SAMPLE_COHORT.read_text("utf-8")))
        ]
        team_1 = [email for *_, email, team in self.rows if team == "Team 1"]
        self.assertEqual(team_1, file_order[0::60])

    def test_exports_teams_of_five(self):
        sizes = {}
        for *_, team in self.rows:
            sizes[team] = sizes.get(team, 0) + 1
        self.assertEqual(len(sizes), 60)
        self.assertEqual(set(sizes.values()), {5})


class ReproduceSampleAllocationTest(TestCase):
    # Export the sample allocation supplied with the assignment.

    def test_matches_sample_allocation_file(self):
        project = Project.objects.create(name="SEG", owner=create_user())
        first_14_students = "".join(
            SAMPLE_COHORT.read_text("utf-8").splitlines(True)[:15]
        )
        cohort_file = SimpleUploadedFile(
            "cohort.csv", first_14_students.encode("utf-8")
        )
        self.assertTrue(import_cohort(project, cohort_file).is_valid)

        expected = SAMPLE_ALLOCATION.read_bytes().decode("utf-8")
        teams = {}
        for row in csv.DictReader(io.StringIO(expected)):
            if row["team"] not in teams:
                teams[row["team"]] = Team.objects.create(
                    project=project, name=row["team"]
                )
            project.students.filter(email=row["email"]).update(team=teams[row["team"]])

        output = io.StringIO()
        write_allocation_csv(project, output)
        # Compare line by line, as the sample's line endings depend on how it was
        # saved and checked out; the export's own line endings are tested above
        self.assertEqual(output.getvalue().splitlines(), expected.splitlines())