
import random

from allocations.services.allocation_data import StudentData


def make_cohort(number_of_students: int, seed: int) -> list[StudentData]:
    """
    Generate synthetic student data for testing.

    Creates students with:
    - Unique email addresses
    - Different gender categories
    - Different ethnicity categories
    - Random C-scores between 0 and 100
    - Different ambition values
    - Different schedule values

    The same seed always produces the same cohort.
    """

    if number_of_students < 0:
        raise ValueError("Number of students cannot be negative.")

    rng = random.Random(seed)

    first_names = [
        "John", "Sarah", "David", "Emma",
        "James", "Olivia", "Daniel", "Sophie"
    ]

    last_names = [
        "Smith", "Jones", "Brown", "Taylor",
        "Wilson", "Davies", "Evans", "Thomas"
    ]

    # Include all gender categories, including undisclosed.
    gender_values = [
        [1, 2, 3, 0][i % 4]
        for i in range(number_of_students)
    ]

    # Include all ethnicity categories, including undisclosed.
    ethnicity_values = [
        [1, 2, 3, 4, 5, 0][i % 6]
        for i in range(number_of_students)
    ]

    # Shuffle demographic values.
    rng.shuffle(gender_values)
    rng.shuffle(ethnicity_values)

    students = []

    for i in range(number_of_students):

        student = StudentData(
            first_name=rng.choice(first_names),
            last_name=rng.choice(last_names),
            email=f"student{i + 1:03d}@example.test",

            gender=gender_values[i],
            ethnicity=ethnicity_values[i],

            c_score=rng.randint(0, 100),

            # New additional attributes.
            ambition=rng.choice([1, 2, 3]),
            schedule=rng.choice([1, 2, 3])
        )

        students.append(student)

    return students
