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
                hard_violations += len(evaluation.violations)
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

DEFAULT_TIME_LIMIT = 15.0   # seconds of search; tune after timing on PythonAnywhere


def find_team_size_policy(policies: list[AllocationPolicy]) -> TeamSizePolicy:
    """Return the single TeamSizePolicy. Every allocation policy must have exactly one."""
    matches = [policy for policy in policies if isinstance(policy, TeamSizePolicy)]
    if len(matches) != 1:
        raise ValueError("An allocation policy must contain exactly one team size policy.")
    return matches[0]


def generate_allocation(
    students: list[StudentData],
    policies: list[AllocationPolicy],
    time_limit: float = DEFAULT_TIME_LIMIT,
    seed: int | None = None,
) -> AllocationResult:
    """Allocate every student to exactly one team, guided by the policies.

    Returns SUCCESS with teams only if every hard condition is satisfied.
    Returns INFEASIBLE when the team sizes are provably impossible, and
    NOT_FOUND when no valid allocation was found before the time limit.
    """
    start = time.monotonic()
    deadline = start + time_limit
    rng = random.Random(seed)

    # 1. Work out the team sizes
    size_policy = find_team_size_policy(policies)
    sizes = plan_team_sizes(len(students), size_policy.min_size, size_policy.max_size)

    if sizes is None and size_policy.hard_condition:
        return AllocationResult(
            status=AllocationStatus.INFEASIBLE,
            message=(
                f"{len(students)} students cannot be split into teams of "
                f"{size_policy.min_size}-{size_policy.max_size}. "
                "Change the team size limits or make the team size rule soft."
            ),
            time_taken=time.monotonic() - start,
        )
    if sizes is None:
        # Soft team size: allow smaller teams; the policy reports the violation
        sizes = plan_team_sizes(len(students), 1, size_policy.max_size)
        if sizes is None:
            return AllocationResult(
                status=AllocationStatus.INFEASIBLE,
                message="There are no students to allocate.",
                time_taken=time.monotonic() - start,
            )

    # 2. Random start, then improve by swapping until the deadline
    teams = make_initial_teams(students, sizes, rng)
    teams = improve(teams, policies, rng, deadline)

    # 3. Judge the final allocation
    final = evaluate(teams, policies)
    elapsed = time.monotonic() - start

    if final.hard_violations > 0:
        return AllocationResult(
            status=AllocationStatus.NOT_FOUND,
            message=(
                "No allocation satisfying all hard conditions was found within "
                f"{time_limit:g} seconds. This does not prove that none exists: "
                "try again, allow more time, or make a condition soft."
            ),
            outcomes=final.outcomes,   # shows which hard conditions were still broken
            time_taken=elapsed,
        )

    unmet = sum(len(outcome.evaluation.violations) for outcome in final.outcomes)
    if unmet == 0:
        message = "All policy conditions were met."
    else:
        message = f"All hard conditions were met. {unmet} soft preference(s) could not be met."

    return AllocationResult(
        status=AllocationStatus.SUCCESS,
        message=message,
        teams=teams,
        outcomes=final.outcomes,
        soft_score=final.soft_score,
        time_taken=elapsed,
    )