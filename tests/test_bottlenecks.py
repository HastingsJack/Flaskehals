"""Scenarios from features/dashboard/review-bottlenecks.feature."""

from unittest.mock import MagicMock

import pytest

from flaskehals.domain.bottlenecks import (
    DEFAULT_STUCK_HOURS,
    ReviewerQueue,
    WaitingPullRequest,
    format_waiting,
    is_stuck,
    load_stuck_hours,
    longest_first,
    reviewer_queues,
)
from flaskehals.repositories.bottlenecks import fetch_waiting_pull_requests


def waiting(
    number: int, hours: float, reviewer: str | None = "Peter"
) -> WaitingPullRequest:
    return WaitingPullRequest(number, f"PR {number}", "Hans", reviewer, hours)


def test_longest_waiting_pull_request_comes_first() -> None:
    ordered = longest_first([waiting(1, 10), waiting(2, 60), waiting(3, 30)])
    assert [pr.number for pr in ordered] == [2, 3, 1]


def test_pull_request_is_stuck_only_after_the_limit() -> None:
    assert is_stuck(waiting(1, 60), 48)
    assert not is_stuck(waiting(2, 10), 48)
    assert not is_stuck(waiting(3, 48), 48)


@pytest.mark.parametrize("value", [None, "", "abc", "0", "-5", "nan", "inf"])
def test_missing_or_invalid_limit_uses_the_default(value: str | None) -> None:
    env = {} if value is None else {"STUCK_PR_HOURS": value}
    assert load_stuck_hours(env) == DEFAULT_STUCK_HOURS


def test_limit_is_read_from_the_environment() -> None:
    assert load_stuck_hours({"STUCK_PR_HOURS": "12.5"}) == 12.5


def test_reviewer_queues_are_ordered_by_queue_length_then_wait() -> None:
    queues = reviewer_queues(
        [waiting(1, 10, "Peter"), waiting(2, 20, "Karen"), waiting(3, 30, "Karen")],
        48,
    )
    assert queues == [
        ReviewerQueue("Karen", 2, 30, False),
        ReviewerQueue("Peter", 1, 10, False),
    ]


def test_queue_shows_the_longest_wait_and_marks_stuck_pull_requests() -> None:
    (queue,) = reviewer_queues([waiting(1, 5), waiting(2, 70)], 48)
    assert (queue.longest_hours, queue.has_stuck) == (70, True)


def test_pull_requests_without_reviewer_are_not_in_a_queue() -> None:
    assert reviewer_queues([waiting(1, 99, None)], 48) == []


@pytest.mark.parametrize(
    ("hours", "text"), [(0.4, "0h"), (30, "30h"), (47.9, "48h"), (60, "2.5d")]
)
def test_waiting_time_is_shown_in_hours_then_days(hours: float, text: str) -> None:
    assert format_waiting(hours) == text


def test_fetch_maps_records_and_sorts_longest_first() -> None:
    driver = MagicMock()
    driver.execute_query.return_value = (
        [
            {"number": 1, "title": "A", "author": "Hans", "reviewer": None,
             "waiting_hours": 5, "seeded": True},
            {"number": 2, "title": "B", "author": None, "reviewer": "Peter",
             "waiting_hours": 50.5, "seeded": False},
        ],
        None,
        None,
    )  # fmt: skip
    result = fetch_waiting_pull_requests(driver)
    assert [(pr.number, pr.reviewer, pr.waiting_hours, pr.seeded) for pr in result] == [
        (2, "Peter", 50.5, False),
        (1, None, 5.0, True),
    ]
