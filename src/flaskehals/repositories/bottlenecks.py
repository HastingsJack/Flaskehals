"""The Neo4j query for pull requests waiting for review.

See features/dashboard/review-bottlenecks.feature.

A pull request is waiting when it is open, not a draft and has no review outcome
yet. Waiting time counts from its creation, because no "ready for review" time is
stored.
"""

from typing import LiteralString

from neo4j import Driver

from flaskehals.domain.bottlenecks import WaitingPullRequest, longest_first
from flaskehals.domain.review_agents import AgentVerdict
from flaskehals.repositories.review_stages import CHANGED_LINES

_WAITING_PULL_REQUESTS: LiteralString = f"""
MATCH (p:PullRequest {{state: 'open'}})
WHERE coalesce(p.draft, false) = false
  AND p.merged_at IS NULL
  AND NOT EXISTS {{ MATCH (c:Comment)-[:ON]->(p) WHERE c.outcome IS NOT NULL }}
RETURN p.number AS number,
       p.title AS title,
       duration.inSeconds(p.created_at, datetime()).seconds / 3600.0
           AS waiting_hours,
       coalesce(p.seeded, false) AS seeded,
       p.priority AS priority,
       {CHANGED_LINES} AS lines,
       [(p)-[:HAS_AGENT_REVIEW]->(r:AgentReview)
           | {{agent: r.agent, verdict: r.verdict, reason: r.reason}}]
           AS agent_reviews,
       head([(a:Developer)-[:AUTHORED]->(p) | a.name]) AS author,
       head([(r:Developer)-[:ASSIGNED_TO_REVIEW]->(p) | r.name]) AS reviewer
"""


def fetch_waiting_pull_requests(driver: Driver) -> list[WaitingPullRequest]:
    records, _, _ = driver.execute_query(_WAITING_PULL_REQUESTS)
    return longest_first(
        [
            WaitingPullRequest(
                number=record["number"],
                title=record["title"],
                author=record["author"],
                reviewer=record["reviewer"],
                waiting_hours=float(record["waiting_hours"]),
                seeded=bool(record["seeded"]),
                priority=record.get("priority"),
                lines=int(record.get("lines") or 0),
                agent_verdicts=tuple(
                    AgentVerdict(row["agent"], row["verdict"], row["reason"])
                    for row in record.get("agent_reviews") or []
                ),
            )
            for record in records
        ]
    )
