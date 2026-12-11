"""The Neo4j query for the review stages of open and recently merged pull requests.

See features/dashboard/review-stages.feature.
Pull requests closed without being merged, and drafts, are left out.
"""

from typing import Any, LiteralString

from neo4j import Driver

from flaskehals.domain.review_stages import (
    ReviewEvent,
    StagePullRequest,
    review_event,
)

CHANGED_LINES: LiteralString = "coalesce(p.additions, 0) + coalesce(p.deletions, 0)"

_STAGE_PULL_REQUESTS: LiteralString = f"""
MATCH (p:PullRequest)
WHERE (p.state = 'open' AND coalesce(p.draft, false) = false AND p.merged_at IS NULL)
   OR p.merged_at >= datetime() - duration({{days: $days}})
WITH p, coalesce(p.merged_at, datetime()) AS ended_at
RETURN p.number AS number,
       p.title AS title,
       p.merged_at IS NOT NULL AS merged,
       {CHANGED_LINES} AS lines,
       duration.inSeconds(p.created_at, ended_at).seconds / 3600.0 AS age_hours,
       duration.inSeconds(p.created_at, datetime()).seconds / 3600.0
           AS created_hours_ago,
       head([(a:Developer)-[:AUTHORED]->(p) | a.name]) AS author,
       head([(r:Developer)-[:ASSIGNED_TO_REVIEW]->(p) | r.name]) AS reviewer,
       [(c:Comment)-[:ON]->(p) | {{
           hours: duration.inSeconds(p.created_at, c.created_at).seconds / 3600.0,
           outcome: c.outcome,
           body: c.body}}] AS comments
"""


def fetch_stage_pull_requests(driver: Driver, days: int) -> list[StagePullRequest]:
    """Open pull requests, and those merged within the last ``days``."""
    records, _, _ = driver.execute_query(_STAGE_PULL_REQUESTS, days=days)
    return [
        StagePullRequest(
            number=record["number"],
            title=record["title"],
            author=record["author"],
            reviewer=record["reviewer"],
            merged=bool(record["merged"]),
            lines=int(record["lines"]),
            age_hours=float(record["age_hours"]),
            created_hours_ago=float(record["created_hours_ago"]),
            events=_events(record["comments"]),
        )
        for record in records
    ]


def _events(comments: list[dict[str, Any]]) -> tuple[ReviewEvent, ...]:
    events = (
        review_event(float(c["hours"]), c["outcome"], c["body"] or "") for c in comments
    )
    return tuple(event for event in events if event is not None)
