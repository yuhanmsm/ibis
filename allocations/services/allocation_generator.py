import random
import time
from dataclasses import dataclass, field
from enum import Enum

from allocations.services.allocation_data import StudentData, TeamData
from allocations.services.policies import AllocationPolicy, PolicyEvaluation
from allocations.services.team_size_policy import TeamSizePolicy


def plan_team_sizes(number_of_students: int, min_size: int, max_size: int) -> list[int] | None:
  
    #Plan the sizes of teams for a given number of students.

    n = number_of_students

    for k in range(1, n + 1):

        # Check whether k is valid
        if not (k * min_size <= n <= k * max_size):
            continue

        base = n // k
        remainder = n % k

        teams = []
        for i in range(k):
            size = base + (1 if i < remainder else 0)
            teams.append(size)

       
        return teams  # Returns the first valid arrangement

                       
    return None # No valid arrangement exists

    

    raise NotImplementedError 

def make_initial_teams(students: list[StudentData], sizes: list[int],
                       rng: random.Random) -> list[TeamData]:
    """Shuffle the students and split them into teams of the given sizes."""
    shuffled = list(students)          # copy, so the caller's list isn't changed
    rng.shuffle(shuffled)

    teams = []
    start = 0                          # your pointer: where the next team begins
    for index, size in enumerate(sizes):
        members = shuffled[start:start + size]
        teams.append(TeamData(name=f"Team {index + 1}", members=members))
        start += size                  # move the pointer past this team
    return teams 

    raise NotImplementedError


# Step 3: AllocationStatus and AllocationResult go here
class AllocationStatus(Enum):
    SUCCESS = "success"          # found teams that break no hard rule
    INFEASIBLE = "infeasible"    # proven impossible (e.g. 7 students, sizes 4-5)
    NOT_FOUND = "not_found"      # searched until the time limit, no valid teams found

@dataclass(frozen=True)
class PolicyOutcome:
    policy: AllocationPolicy        # gives name, priority, hard_condition
    evaluation: PolicyEvaluation    # gives score, violations, satisfied

@dataclass
class AllocationResult:
    status: AllocationStatus
    message: str                                   # plain-English summary for the user
    teams: list[TeamData] = field(default_factory=list)          # empty unless SUCCESS
    outcomes: list[PolicyOutcome] = field(default_factory=list)  # one per policy
    soft_score: float | None = None                # weighted soft score, 0-1
    time_taken: float = 0.0                        # seconds

    @property
    def is_valid(self) -> bool:
        """True only when teams were produced that satisfy every hard condition."""
        return self.status == AllocationStatus.SUCCESS

@dataclass
class Evaluation:
    """How well one set of teams satisfies the policies."""
    hard_violations: int              # number of HARD policies that were broken
    soft_score: float                 # weighted average of SOFT policy scores, 0-1
    outcomes: list[PolicyOutcome]    # every policy with its evaluation, for the report
    
def evaluate(teams: list[TeamData], policies: list[AllocationPolicy]) -> Evaluation:
    """Run every policy on the teams and summarise the result."""
    hard_violations = 0
    weighted_total = 0.0
    total_priority = 0
    outcomes = []

    for policy in policies:
        evaluation = policy.evaluate_teams(teams)
        outcomes.append(PolicyOutcome(policy, evaluation))

        if policy.hard_condition:
            if not evaluation.satisfied:                          # (a)
                hard_violations += 1
        else:
            weighted_total += evaluation.score * policy.priority  # (b)
            total_priority += policy.priority

    if total_priority == 0:                                       # (c)
        soft_score = 1.0
    else: 
        soft_score = weighted_total / total_priority

    return Evaluation(hard_violations, soft_score, outcomes)
    


def is_better(a: Evaluation, b: Evaluation) -> bool:
    """True if evaluation a is strictly better than evaluation b.

    Fewer broken hard conditions always wins. If those are equal,
    the higher soft score wins. An exact tie is not 'better'.
    """
    if a.hard_violations != b.hard_violations:
        return a.hard_violations < b.hard_violations
    return a.soft_score > b.soft_score

def improve(
    teams: list[TeamData],
    policies: list[AllocationPolicy],
    rng: random.Random,
    deadline: float
) -> list[TeamData]:
    """
    Improve an allocation by swapping students between different teams.

    A swap is accepted only if it improves the evaluation.
    The algorithm stops when the deadline is reached.
    """

    improved_teams = [
        TeamData(
            name=team.name,
            members=list(team.members)
        )
        for team in teams
    ]

    non_empty_teams = [
        index
        for index, team in enumerate(improved_teams)
        if team.members
    ]
    if len(non_empty_teams) < 2:
        return improved_teams

    current_evaluation = evaluate(improved_teams, policies)   # evaluate the initial allocation.

    while time.monotonic() < deadline:                        # try swapping until the deadline.

        team_a, team_b = rng.sample(non_empty_teams, 2)       # select two teams randomly.

        members_a = improved_teams[team_a].members
        members_b = improved_teams[team_b].members

        student_a_index = rng.randrange(len(members_a))       # select one random student from each team.
        student_b_index = rng.randrange(len(members_b))

        student_a = members_a[student_a_index]
        student_b = members_b[student_b_index]

        members_a[student_a_index] = student_b                # swap the students.
        members_b[student_b_index] = student_a

        new_evaluation = evaluate(improved_teams, policies)   # evaluate the new allocation.

        if is_better(new_evaluation, current_evaluation):     # if the new allocation is better, keep the swap.
                                                              
            current_evaluation = new_evaluation

        else:
            members_a[student_a_index] = student_a            # undo the swap.
            members_b[student_b_index] = student_b

    return improved_teams
