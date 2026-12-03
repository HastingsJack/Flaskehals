"""Pull requests waiting for review, and the review queue per reviewer.

No Streamlit code here. See features/dashboard/review-bottlenecks.feature.

A pull request is waiting when it is open, not a draft and has no review outcome
yet. Waiting time counts from its creation, because no "ready for review" time is
stored.
"""

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import LiteralString

from neo4j import Driver

STUCK_HOURS_ENV = "STUCK_PR_HOURS"
DEFAULT_STUCK_HOURS = 48.0

_WAITING_PULL_REQUESTS: LiteralString = """
MATCH (p:PullRequest {state: 'open'})
WHERE coalesce(p.draft, false) = false
  AND p.merged_at IS NULL
  AND NOT EXISTS { MATCH (c:Comment)-[:ON]->(p) WHERE c.outcome IS NOT NULL }
RETURN p.number AS number,
       p.title AS title,
       duration.inSeconds(p.created_at, datetime()).seconds / 3600.0
           AS waiting_hours,
       coalesce(p.seeded, false) AS seeded,
       head([(a:Developer)-[:AUTHORED]->(p) | a.name]) AS author,
       head([(r:Developer)-[:ASSIGNED_TO_REVIEW]->(p) | r.name]) AS reviewer
"""


@dataclass(frozen=True)
class WaitingPullRequest:
    number: int
    title: str
    author: str | None
    reviewer: str | None
    waiting_hours: float
    seeded: bool = False


@dataclass(frozen=True)
class ReviewerQueue:
    reviewer: str
    waiting: int
    longest_hours: float
    has_stuck: bool


def load_stuck_hours(env: Mapping[str, str] | None = None) -> float:
    """The stuck limit in hours. A missing or invalid value gives the default."""
    if env is None:
        env = os.environ
    try:
        hours = float(env.get(STUCK_HOURS_ENV, ""))
    except ValueError:
        return DEFAULT_STUCK_HOURS
    return hours if math.isfinite(hours) and hours > 0 else DEFAULT_STUCK_HOURS


def is_stuck(pull_request: WaitingPullRequest, stuck_hours: float) -> bool:
    return pull_request.waiting_hours > stuck_hours


def longest_first(
    pull_requests: list[WaitingPullRequest],
) -> list[WaitingPullRequest]:
    return sorted(pull_requests, key=lambda pr: (-pr.waiting_hours, pr.number))


def reviewer_queues(
    pull_requests: list[WaitingPullRequest], stuck_hours: float
) -> list[ReviewerQueue]:
    """Longest queue first. Pull requests without a reviewer have no queue."""
    by_reviewer: dict[str, list[WaitingPullRequest]] = {}
    for pr in pull_requests:
        if pr.reviewer is not None:
            by_reviewer.setdefault(pr.reviewer, []).append(pr)
    queues = [
        ReviewerQueue(
            reviewer=reviewer,
            waiting=len(waiting),
            longest_hours=max(pr.waiting_hours for pr in waiting),
            has_stuck=any(is_stuck(pr, stuck_hours) for pr in waiting),
        )
        for reviewer, waiting in by_reviewer.items()
    ]
    return sorted(queues, key=lambda q: (-q.waiting, -q.longest_hours, q.reviewer))


def format_waiting(hours: float) -> str:
    """Hours below two days, days from then on."""
    return f"{hours:.0f}h" if hours < 48 else f"{hours / 24:.1f}d"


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
            )
            for record in records
        ]
    )
