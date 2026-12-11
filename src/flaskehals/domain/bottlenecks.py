"""Pull requests waiting for review, and the review queue per reviewer.

See features/dashboard/review-bottlenecks.feature.

A pull request is waiting when it is open, not a draft and has no review outcome
yet. Waiting time counts from its creation, because no "ready for review" time is
stored.
"""

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass

from flaskehals.domain.review_agents import AgentVerdict

STUCK_HOURS_ENV = "STUCK_PR_HOURS"
DEFAULT_STUCK_HOURS = 48.0


@dataclass(frozen=True)
class WaitingPullRequest:
    number: int
    title: str
    author: str | None
    reviewer: str | None
    waiting_hours: float
    seeded: bool = False
    priority: str | None = None
    lines: int = 0
    agent_verdicts: tuple[AgentVerdict, ...] = ()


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
