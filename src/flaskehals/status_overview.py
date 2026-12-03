"""Pull request and task counts for the dashboard charts.

No Streamlit code here. See features/dashboard/pr-task-status-dashboard.feature.

An item is inside the time window when it was created or updated within it:
pull requests use updated_at, tasks use their assignment or creation time.
Pass ``developer=None`` to include every developer.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import LiteralString

from neo4j import Driver

from flaskehals.pr_status import PullRequestStatus, classify_rows, summarise

MIN_DAYS = 1
MAX_DAYS = 30

CHART_STATUSES = (
    PullRequestStatus.DRAFT,
    PullRequestStatus.OPEN,
    PullRequestStatus.MERGED,
    PullRequestStatus.CLOSED,
)

NOT_STARTED = "Not started"
OPEN_PR = "Open PR"
FINISHED = "Finished"
TASK_PROGRESS = (NOT_STARTED, OPEN_PR, FINISHED)

_PROGRESS_OF_STATUS = {
    PullRequestStatus.NO_PR: NOT_STARTED,
    PullRequestStatus.OPEN: OPEN_PR,
    PullRequestStatus.DRAFT: OPEN_PR,
    PullRequestStatus.MERGED: FINISHED,
    PullRequestStatus.CLOSED: FINISHED,
}

_WINDOW: LiteralString = "datetime() - duration({days: $days})"

_AUTHORED_PRS: LiteralString = f"""
MATCH (p:PullRequest)
WHERE p.updated_at >= {_WINDOW}
  AND ($developer IS NULL
       OR EXISTS {{ (:Developer {{name: $developer}})-[:AUTHORED]->(p) }})
RETURN p.state AS state, p.draft AS draft, p.merged_at IS NOT NULL AS merged
"""

# Own pull requests are excluded so only real review work is counted.
_REVIEW_PRS: LiteralString = f"""
MATCH (d:Developer {{name: $developer}})-[:ASSIGNED_TO_REVIEW]->(p:PullRequest)
WHERE p.updated_at >= {_WINDOW} AND NOT (d)-[:AUTHORED]->(p)
RETURN p.state AS state, p.draft AS draft, p.merged_at IS NOT NULL AS merged
"""

_TASKS: LiteralString = f"""
MATCH (t:Task)
WHERE coalesce(t.assigned_at, t.created_at) >= {_WINDOW}
  AND ($developer IS NULL
       OR EXISTS {{ (:Developer {{name: $developer}})-[:ASSIGNED_TO]->(t) }})
RETURN [(t)-[:HAS_PULL_REQUEST]->(pr:PullRequest) | {{
    state: pr.state, draft: pr.draft, merged: pr.merged_at IS NOT NULL
}}] AS pull_requests
"""

# Needs review: an open pull request with a reviewer and no review outcome yet.
_SUMMARY: LiteralString = f"""
MATCH (p:PullRequest)
WHERE $developer IS NULL
   OR EXISTS {{ (:Developer {{name: $developer}})-[:AUTHORED]->(p) }}
WITH p, p.state = 'open' AND coalesce(p.draft, false) = false AS is_open,
     p.merged_at >= {_WINDOW} AS merged_in_window
RETURN count(CASE WHEN is_open THEN 1 END) AS open_pull_requests,
       count(CASE WHEN is_open
                   AND EXISTS {{ MATCH (p)<-[:ASSIGNED_TO_REVIEW]-(:Developer) }}
                   AND NOT EXISTS {{ MATCH (c:Comment)-[:ON]->(p)
                                    WHERE c.outcome IS NOT NULL }}
                  THEN 1 END) AS needs_review,
       count(CASE WHEN merged_in_window THEN 1 END) AS merged,
       avg(CASE WHEN merged_in_window
                THEN duration.inSeconds(p.created_at, p.merged_at).seconds END)
           / 3600.0 AS avg_hours_to_merge
"""

_MERGED_PER_DAY: LiteralString = f"""
MATCH (:Developer {{name: $developer}})-[:AUTHORED]->(p:PullRequest)
WHERE p.merged_at >= {_WINDOW}
RETURN toString(date(p.merged_at)) AS day, count(*) AS count
"""


@dataclass(frozen=True)
class ReviewSummary:
    open_pull_requests: int = 0
    needs_review: int = 0
    merged: int = 0
    # None when nothing was merged inside the window.
    avg_hours_to_merge: float | None = None


@dataclass(frozen=True)
class StatusOverview:
    pull_requests: dict[PullRequestStatus, int]
    # Tasks per progress (see TASK_PROGRESS).
    tasks: dict[str, int]
    # Only filled when a developer is selected.
    reviews: dict[PullRequestStatus, int]
    merged_per_day: dict[date, int]
    summary: ReviewSummary = ReviewSummary()

    @property
    def total_pull_requests(self) -> int:
        return sum(self.pull_requests.values())

    @property
    def total_tasks(self) -> int:
        return sum(self.tasks.values())

    @property
    def has_activity(self) -> bool:
        return bool(
            self.total_pull_requests
            or self.total_tasks
            or sum(self.reviews.values())
            or sum(self.merged_per_day.values())
        )


def count_statuses(rows: list[dict[str, object]]) -> dict[PullRequestStatus, int]:
    """Count rows per status, with zero for statuses that do not occur."""
    counted = Counter(classify_rows(rows))
    return {status: counted[status] for status in CHART_STATUSES}


def count_task_progress(tasks: list[dict[str, object]]) -> dict[str, int]:
    """Count tasks per progress, judged by the status that wins among their PRs."""
    counted = Counter(
        _PROGRESS_OF_STATUS[summarise(classify_rows(task["pull_requests"]))[0]]  # type: ignore[arg-type]
        for task in tasks
    )
    return {progress: counted[progress] for progress in TASK_PROGRESS}


def days_in_window(days: int, today: date) -> list[date]:
    return [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]


def fill_missing_days(
    counts: dict[date, int], days: int, today: date
) -> dict[date, int]:
    return {day: counts.get(day, 0) for day in days_in_window(days, today)}


def fetch_status_overview(
    driver: Driver, days: int, developer: str | None
) -> StatusOverview:
    if not MIN_DAYS <= days <= MAX_DAYS:
        raise ValueError(f"days must be between {MIN_DAYS} and {MAX_DAYS}")
    params = {"days": days, "developer": developer}

    def run(query: LiteralString) -> list[dict[str, object]]:
        records, _, _ = driver.execute_query(query, params)
        return [record.data() for record in records]

    pull_requests = count_statuses(run(_AUTHORED_PRS))
    tasks = count_task_progress(run(_TASKS))
    reviews = {status: 0 for status in CHART_STATUSES}
    merged_per_day: dict[date, int] = {}
    if developer is not None:
        reviews = count_statuses(run(_REVIEW_PRS))
        per_day = {
            date.fromisoformat(str(row["day"])): int(str(row["count"]))
            for row in run(_MERGED_PER_DAY)
        }
        merged_per_day = fill_missing_days(per_day, days, datetime.now(UTC).date())
    (row,) = run(_SUMMARY)
    summary = ReviewSummary(**row)  # type: ignore[arg-type]
    return StatusOverview(pull_requests, tasks, reviews, merged_per_day, summary)  # type: ignore[arg-type]
