"""GitHub status of a task, derived from its synced pull requests.

Pure logic: no Streamlit, no database, no GitHub calls.
"""

from collections.abc import Iterable, Mapping
from enum import Enum


class PullRequestStatus(Enum):
    NO_PR = "No PR"
    DRAFT = "Draft"
    OPEN = "Open"
    MERGED = "Merged"
    CLOSED = "Closed"


# Which status wins when a task has several pull requests: unfinished work
# first, then finished work.
_PRIORITY = (
    PullRequestStatus.OPEN,
    PullRequestStatus.DRAFT,
    PullRequestStatus.MERGED,
    PullRequestStatus.CLOSED,
)


def classify(
    state: str | None, draft: bool | None, merged: bool | None
) -> PullRequestStatus:
    """Status of one pull request. A missing state counts as open."""
    if merged:
        return PullRequestStatus.MERGED
    if state == "closed":
        return PullRequestStatus.CLOSED
    if draft:
        return PullRequestStatus.DRAFT
    return PullRequestStatus.OPEN


def classify_rows(
    rows: Iterable[Mapping[str, object]],
) -> tuple[PullRequestStatus, ...]:
    """Classify rows with ``state``, ``draft`` and ``merged`` keys."""
    statuses = []
    for row in rows:
        state = row.get("state")
        statuses.append(
            classify(
                state if isinstance(state, str) else None,
                bool(row.get("draft")),
                bool(row.get("merged")),
            )
        )
    return tuple(statuses)


def summarise(
    statuses: Iterable[PullRequestStatus],
) -> tuple[PullRequestStatus, int]:
    """The status to show for a task, and how many pull requests it has."""
    found = tuple(statuses)
    for status in _PRIORITY:
        if status in found:
            return status, len(found)
    return PullRequestStatus.NO_PR, 0


def is_finished(statuses: Iterable[PullRequestStatus]) -> bool:
    """True when the task's status is Merged or Closed (no open or draft PR left)."""
    status, _ = summarise(statuses)
    return status in (PullRequestStatus.MERGED, PullRequestStatus.CLOSED)
