
from django.test import SimpleTestCase

from allocations.tests.services.helpers import make_cohort

class MakeCohortTests(SimpleTestCase):
    def test_creates_requested_number_of_students(self):

        students = make_cohort(300, seed=42)
        self.assertEqual(len(students), 300)

    def test_all_students_have_unique_emails(self):
        students = make_cohort(300, seed=42)
        emails = [student.email for student in students]

        self.assertEqual(len(emails), len(set(emails)))

    def test_gender_values_are_valid(self):
        students = make_cohort(300, seed=42)
        for student in students:
            self.assertIn(student.gender, [0, 1, 2, 3])

    def test_ethnicity_values_are_valid(self):
        students = make_cohort(300, seed=42)
        for student in students:
            self.assertIn(student.ethnicity, [0, 1, 2, 3, 4, 5])

    def test_c_scores_are_valid(self):
        students = make_cohort(300, seed=42)
        for student in students:
            self.assertIsNotNone(student.c_score)
            self.assertGreaterEqual(student.c_score, 0)
            self.assertLessEqual(student.c_score, 100)

    def test_undisclosed_values_are_included(self):
        students = make_cohort(300, seed=42)
        self.assertTrue(
            any(student.gender == 0 for student in students)
        )

        self.assertTrue(
            any(student.ethnicity == 0 for student in students)
        )

    def test_same_seed_produces_same_cohort(self):
        cohort1 = make_cohort(100, seed=42)
        cohort2 = make_cohort(100, seed=42)
        self.assertEqual(cohort1, cohort2)

    def test_zero_students_returns_empty_list(self):
        students = make_cohort(0, seed=42)
        self.assertEqual(students, [])

    def test_negative_number_raises_error(self):
        with self.assertRaises(ValueError):
            make_cohort(-1, seed=42)
    
    def test_cohort_contains_mixed_values(self):
        students = make_cohort(300, seed=42)

        genders = {student.gender for student in students}
        ethnicities = {student.ethnicity for student in students}
        scores = {student.c_score for student in students}

        self.assertGreater(len(genders), 1)
        self.assertGreater(len(ethnicities), 1)
        self.assertGreater(len(scores), 1)

    
    def test_additional_attributes_are_valid(self):

        students = make_cohort(300, seed=42)

        for student in students:
            self.assertIn(student.ambition, [1, 2, 3])
            self.assertIn(student.schedule, [1, 2, 3])

    def test_additional_attributes_contain_mixed_values(self):

        students = make_cohort(300, seed=42)

        ambitions = {student.ambition for student in students}
        schedules = {student.schedule for student in students}

        self.assertGreater(len(ambitions), 1)
        self.assertGreater(len(schedules), 1)
