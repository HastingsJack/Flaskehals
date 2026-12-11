"""Mock team and pull requests for the seed (features/data/*.feature).

Pure and deterministic: the same call gives the same data, with dates counted
back from ``now``. Nothing here touches Neo4j, so it can be tested directly.
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from flaskehals.domain.developer_scoring import EXPERIENCE_LEVELS
from flaskehals.domain.interpretation import READY_FOR_REVIEW, ReviewOutcome
from flaskehals.domain.review_agents import (
    AGENTS,
    APPROVE,
    CHANGES,
    AgentVerdict,
)

MOCK_REPOSITORY = "mock/flaskehals-demo"
FIRST_PULL_REQUEST_NUMBER = 9000

FRONTEND = "Frontend"
BACKEND = "Backend"
DEVOPS = "DevOps"
FULL_STACK = "Full-stack"


@dataclass(frozen=True)
class DeveloperSpec:
    name: str
    role: str
    experience_level: str
    picture: str
    pull_request_count: int


TEAM = (
    DeveloperSpec("Hans", FULL_STACK, "senior", "hans.jpeg", 24),
    DeveloperSpec("Niels", FULL_STACK, "senior", "niels.png", 24),
    DeveloperSpec("Peter", DEVOPS, "mid", "peter.png", 18),
    DeveloperSpec("Karen", FRONTEND, "junior", "karen.jpeg", 12),
    DeveloperSpec("Ole", BACKEND, "junior", "ole.jpeg", 12),
)

# Which area each of a developer's pull requests touches, in order.
_AREAS_BY_ROLE = {
    FRONTEND: (FRONTEND,),
    BACKEND: (BACKEND,),
    DEVOPS: (DEVOPS,),
    FULL_STACK: (BACKEND, FRONTEND, BACKEND, FRONTEND, DEVOPS),
}

_TITLES = {
    FRONTEND: (
        "Style the task list",
        "Add dark mode toggle",
        "Fix button alignment on the dashboard",
        "Polish the developer card layout",
        "Show a spinner while syncing",
        "Improve form validation messages",
        "Make the charts responsive",
        "Fix focus order in the login form",
    ),
    BACKEND: (
        "Add retries to the GitHub client",
        "Handle GitHub rate limits",
        "Validate webhook payloads",
        "Speed up the workload query",
        "Paginate the task query",
        "Fix reviewer score rounding",
        "Cache developer lookups",
        "Fail clearly on missing configuration",
    ),
    DEVOPS: (
        "Add a CI workflow for pytest",
        "Add a Dockerfile for the app",
        "Pin dependencies in the lockfile",
        "Add a deploy workflow",
        "Run Neo4j with docker-compose",
        "Cache uv in CI",
        "Add pre-commit hooks",
        "Add a container health check",
    ),
}

_REVIEW_COMMENTS = (
    "Looks good, small naming nit.",
    "Can you add a test for the edge case?",
    "This reads clearly, thanks.",
    "Please split this out of the main function.",
    "Approved from my side.",
)

# What each agent says when it approves, and when it asks for changes.
_AGENT_REASONS = {
    "Security": (
        "No secrets, unvalidated input or permission changes.",
        "An API token is hardcoded instead of read from the environment.",
    ),
    "Correctness": (
        "The logic handles the empty and error cases.",
        "A failed request is ignored, so the caller gets stale data.",
    ),
    "Testing": (
        "The new behaviour is covered by a focused test.",
        "The new branch has no test.",
    ),
    "Conventions": (
        "Follows the layering, naming and type hints of the project.",
        "The page runs a Cypher query directly instead of going through a service.",
    ),
    "Simplicity": (
        "Small, focused change without extra abstraction.",
        "The change mixes a refactor with the feature and is hard to review.",
    ),
}

READY_BODY = f"[{READY_FOR_REVIEW}] Fixed, ready for another look."

# Review steps of the open pull requests that are not drafts, in turn. Most
# still wait for a first review, so the waiting list stays full, and the rest
# show every later stage (features/dashboard/review-stages.feature).
_OPEN_REVIEW_STEPS: tuple[tuple[str, ...], ...] = (
    (),
    (),
    (ReviewOutcome.CHANGES_REQUESTED,),
    (),
    (ReviewOutcome.CHANGES_REQUESTED, READY_FOR_REVIEW),
    (),
    (ReviewOutcome.APPROVED,),
)

# Which agents ask for changes, per waiting pull request in turn. Together they
# give every review level, including a Security veto.
_AGENTS_ASKING_FOR_CHANGES: tuple[tuple[str, ...], ...] = (
    (),
    ("Security",),
    ("Testing",),
    (),
    ("Testing", "Simplicity"),
    ("Conventions",),
    ("Security", "Correctness"),
)

# Reviewers per author. Juniors are reviewed by the seniors, and the seniors
# sometimes by a junior or each other.
_REVIEWERS = {
    "Hans": ("Niels", "Karen", "Niels", "Ole"),
    "Niels": ("Hans", "Ole", "Hans", "Karen"),
    "Peter": ("Hans", "Niels"),
    "Karen": ("Hans", "Niels"),
    "Ole": ("Niels", "Hans"),
}

# Size of a pull request by level: (minimum files, extra files, lines per file).
_SIZE_BY_LEVEL = {"junior": (1, 3, 12), "mid": (3, 6, 25), "senior": (5, 12, 40)}

# Days since merge. Spread over the 7 and 30 day statistics windows.
_MERGED_DAYS_AGO = (1, 3, 5, 10, 15, 22, 35, 50, 70)
_PRIORITIES = ("low", "medium", "high", "critical")


@dataclass(frozen=True)
class SeedComment:
    github_id: int
    author: str  # also the developer who WROTE it
    body: str
    created_at: datetime
    outcome: str | None


@dataclass(frozen=True)
class SeedPullRequest:
    github_id: int
    number: int
    title: str
    area: str
    author: str
    reviewer: str
    state: str  # "open" or "closed"
    draft: bool
    priority: str
    created_at: datetime
    merged_at: datetime | None
    closed_at: datetime | None
    additions: int
    deletions: int
    changed_files: int
    comments: tuple[SeedComment, ...]
    agent_verdicts: tuple[AgentVerdict, ...] = ()

    @property
    def is_waiting(self) -> bool:
        """The same rule as the Review Desk's waiting list."""
        return (
            self.state == "open"
            and not self.draft
            and all(comment.outcome is None for comment in self.comments)
        )

    @property
    def url(self) -> str:
        return f"https://github.com/{MOCK_REPOSITORY}/pull/{self.number}"

    @property
    def labels(self) -> tuple[str, ...]:
        return (
            f"dev:{self.author}",
            f"reviewer:{self.reviewer}",
            f"priority:{self.priority}",
            self.area.lower(),
        )


@dataclass(frozen=True)
class SeedData:
    developers: tuple[DeveloperSpec, ...]
    pull_requests: tuple[SeedPullRequest, ...]


def build_seed_data(now: datetime, team: tuple[DeveloperSpec, ...] = TEAM) -> SeedData:
    for developer in team:
        if developer.experience_level not in EXPERIENCE_LEVELS:
            raise ValueError(
                f"Unknown experience level {developer.experience_level!r} "
                f"for {developer.name}. Use one of {sorted(EXPERIENCE_LEVELS)}."
            )
    pull_requests: list[SeedPullRequest] = []
    open_turn = 0
    for developer in team:
        for index in range(developer.pull_request_count):
            open_steps = _OPEN_REVIEW_STEPS[open_turn % len(_OPEN_REVIEW_STEPS)]
            pr = _build_pull_request(
                developer, index, len(pull_requests), open_steps, now
            )
            if pr.state == "open" and not pr.draft:
                open_turn += 1
            pull_requests.append(pr)
    return SeedData(developers=team, pull_requests=_with_agent_verdicts(pull_requests))


def _with_agent_verdicts(
    pull_requests: list[SeedPullRequest],
) -> tuple[SeedPullRequest, ...]:
    result = []
    waiting_count = 0
    for pr in pull_requests:
        if pr.is_waiting:
            asking = _AGENTS_ASKING_FOR_CHANGES[
                waiting_count % len(_AGENTS_ASKING_FOR_CHANGES)
            ]
            pr = replace(pr, agent_verdicts=_agent_verdicts(asking))
            waiting_count += 1
        result.append(pr)
    return tuple(result)


def _agent_verdicts(asking_for_changes: tuple[str, ...]) -> tuple[AgentVerdict, ...]:
    verdicts = []
    for agent in AGENTS:
        approve_reason, changes_reason = _AGENT_REASONS[agent.name]
        if agent.name in asking_for_changes:
            verdicts.append(AgentVerdict(agent.name, CHANGES, changes_reason))
        else:
            verdicts.append(AgentVerdict(agent.name, APPROVE, approve_reason))
    return tuple(verdicts)


def _build_pull_request(
    developer: DeveloperSpec,
    index: int,
    sequence: int,
    open_steps: tuple[str, ...],
    now: datetime,
) -> SeedPullRequest:
    areas = _AREAS_BY_ROLE[developer.role]
    area = areas[index % len(areas)]
    titles = _TITLES[area]
    # Titles repeat after a full round, so the round number keeps them unique.
    title = titles[index % len(titles)]
    if index >= len(titles):
        title = f"{title} (#{index // len(titles) + 1})"

    # Infrastructure work by anyone else is reviewed by the DevOps developer.
    reviewer = _REVIEWERS[developer.name][index % len(_REVIEWERS[developer.name])]
    if area == DEVOPS and developer.role != DEVOPS:
        reviewer = "Peter"

    # Every sixth pull request is still open, every sixth after that is not merged.
    is_open = index % 6 == 5
    merged = index % 6 not in (4, 5)
    draft = index == 5
    days_ago = _MERGED_DAYS_AGO[index % len(_MERGED_DAYS_AGO)]
    closed_at = None if is_open else now - timedelta(days=days_ago)

    if is_open:
        steps = () if draft else open_steps
    elif merged:
        steps = (ReviewOutcome.CHANGES_REQUESTED, READY_FOR_REVIEW) * (index % 3) + (
            ReviewOutcome.APPROVED,
        )
    else:
        steps = (ReviewOutcome.CHANGES_REQUESTED,)
    timeline = _review_timeline(steps, sequence)
    if is_open:
        # Between 7 and 66 hours in the current stage, so a few cross the
        # default stuck limit of 48 hours and the rest do not.
        last_step = timeline[-1][0] if timeline else 0
        created_at = now - timedelta(hours=last_step + 7 + (sequence * 11) % 60)
    elif merged and closed_at is not None:
        # Merged shortly after the approval, so the merge date stays where it was.
        hours_to_merge = timeline[-1][0] + 1 + sequence % 4
        created_at = closed_at - timedelta(hours=hours_to_merge)
    else:
        created_at = now - timedelta(days=days_ago + 2, hours=sequence % 5)

    minimum_files, extra_files, lines_per_file = _SIZE_BY_LEVEL[
        developer.experience_level
    ]
    changed_files = minimum_files + (index * 3) % extra_files
    additions = changed_files * lines_per_file + index * 7
    github_id = -(FIRST_PULL_REQUEST_NUMBER + sequence)

    return SeedPullRequest(
        github_id=github_id,
        number=FIRST_PULL_REQUEST_NUMBER + sequence,
        title=title,
        area=area,
        author=developer.name,
        reviewer=reviewer,
        state="open" if is_open else "closed",
        draft=draft,
        # Shifted every sixth PR, so the open ones (index % 6 == 5) are not all
        # critical, which would stop every seeded agent result from being Fast-track.
        priority=_PRIORITIES[(index + index // 6) % len(_PRIORITIES)],
        created_at=created_at,
        merged_at=closed_at if merged else None,
        closed_at=closed_at,
        additions=additions,
        deletions=additions // 4,
        changed_files=changed_files,
        comments=_build_comments(
            developer.name, reviewer, index, sequence, created_at, timeline
        ),
    )


def _review_timeline(steps: tuple[str, ...], sequence: int) -> list[tuple[int, str]]:
    """Hours after creation of each review step.

    The waits vary with the sequence number only, not with the size of the pull
    request, so the seed does not build in the relation the size view looks for.
    """
    hours = 2 + (sequence * 7) % 40  # waiting for the first review
    timeline = []
    for step in steps:
        timeline.append((hours, step))
        if step == ReviewOutcome.CHANGES_REQUESTED:
            hours += 3 + sequence % 6  # rework
        else:
            hours += 4 + (sequence * 5) % 20  # waiting for the re-review
    return timeline


def _build_comments(
    author: str,
    reviewer: str,
    index: int,
    sequence: int,
    created_at: datetime,
    timeline: list[tuple[int, str]],
) -> tuple[SeedComment, ...]:
    """A reviewer comment per review outcome, and an author comment per ready marker."""
    return tuple(
        SeedComment(
            github_id=-(900000 + sequence * 10 + position),
            author=author if step == READY_FOR_REVIEW else reviewer,
            body=READY_BODY
            if step == READY_FOR_REVIEW
            else _REVIEW_COMMENTS[(index + position) % len(_REVIEW_COMMENTS)],
            created_at=created_at + timedelta(hours=hours),
            outcome=None if step == READY_FOR_REVIEW else step,
        )
        for position, (hours, step) in enumerate(timeline)
    )
