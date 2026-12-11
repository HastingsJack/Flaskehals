"""Pull request and task counts for the dashboard charts.

See features/dashboard/pr-task-status-dashboard.feature.

An item is inside the time window when it was created or updated within it:
pull requests use updated_at, tasks use their assignment or creation time.
Pass ``developer=None`` to include every developer.
"""

from datetime import UTC, date, datetime
from typing import LiteralString

from neo4j import Driver

from flaskehals.domain.status_overview import (
    CHART_STATUSES,
    ReviewSummary,
    StatusOverview,
    count_statuses,
    count_task_progress,
    fill_missing_days,
)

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


def fetch_status_overview(
    driver: Driver, days: int, developer: str | None
) -> StatusOverview:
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
