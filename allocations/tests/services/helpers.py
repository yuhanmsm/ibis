
import random

from allocations.services.allocation_data import StudentData

def make_cohort(number_of_students: int, seed: int) -> list[StudentData]:
    """
    Generate synthetic student data for testing.

    Creates students with:
    - Unique email addresses
    - Different gender categories, including undisclosed values
    - Different ethnicity categories, including undisclosed values
    - Random C-scores between 0 and 100

    The same seed produces the same cohort.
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

    gender_values = [
        [1, 2, 3, 0][i % 4]                      # Create balanced gender values.
        for i in range(number_of_students)       # 0 means undisclosed.
    ]

    ethnicity_values = [
        [1, 2, 3, 4, 5, 0][i % 6]                 # Create balanced ethnicity values.
        for i in range(number_of_students)        # 0 means undisclosed.
    ]

    rng.shuffle(gender_values)                    # Shuffle categories to make their distribution random.
    rng.shuffle(ethnicity_values)

    students = []
    for i in range(number_of_students):
        student = StudentData(
            first_name=rng.choice(first_names),
            last_name=rng.choice(last_names),

            email=f"student{i + 1:03d}@example.test",  # Each student must have a unique email.

            gender=gender_values[i],
            ethnicity=ethnicity_values[i],

            c_score=rng.randint(0, 100)             # Generate a random C-score between 0 and 100.
        )
        students.append(student)
    return students
