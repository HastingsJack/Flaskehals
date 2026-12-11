"""Scenarios from features/dashboard/review-stages.feature."""

from datetime import UTC, datetime
from typing import Any

import pytest
from conftest import seed_histories

from flaskehals.domain.interpretation import READY_FOR_REVIEW, ReviewOutcome
from flaskehals.domain.review_stages import (
    ReviewEvent,
    Stage,
    StagePullRequest,
    after_first_review,
    busiest_stage,
    count_later_stages,
    is_stuck_in_stage,
    stage_history,
    time_in_window,
)
from flaskehals.repositories.review_stages import fetch_stage_pull_requests

CHANGES = ReviewOutcome.CHANGES_REQUESTED
APPROVED = ReviewOutcome.APPROVED
READY = READY_FOR_REVIEW


def pull_request(
    age: float,
    *events: tuple[float, str],
    merged: bool = False,
    number: int = 1,
    created_ago: float | None = None,
) -> StagePullRequest:
    """``created_ago`` defaults to ``age``: an open pull request created ``age`` hours ago."""
    return StagePullRequest(
        number=number,
        title="PR",
        author="Ole",
        reviewer="Hans",
        merged=merged,
        lines=50,
        age_hours=age,
        created_hours_ago=age if created_ago is None else created_ago,
        events=tuple(ReviewEvent(hours, kind) for hours, kind in events),
    )


# Stage rules


def test_new_pull_request_waits_for_its_first_review() -> None:
    history = stage_history(pull_request(30))
    assert history.stage == Stage.FIRST_REVIEW
    assert history.hours_in_stage == 30


def test_request_for_changes_sends_it_to_rework() -> None:
    assert stage_history(pull_request(30, (10, CHANGES))).stage == Stage.REWORK


def test_ready_marker_starts_the_wait_for_a_re_review() -> None:
    history = stage_history(pull_request(30, (10, CHANGES), (18, READY)))
    assert history.stage == Stage.RE_REVIEW
    assert history.hours_in_stage == 12


def test_approval_starts_the_wait_for_the_merge() -> None:
    assert stage_history(pull_request(30, (10, APPROVED))).stage == Stage.MERGE


def test_approval_without_ready_marker_ends_the_rework() -> None:
    history = stage_history(pull_request(30, (10, CHANGES), (25, APPROVED)))
    assert history.hours[Stage.REWORK] == 15
    assert history.hours[Stage.MERGE] == 5
    assert history.hours[Stage.RE_REVIEW] == 0


def test_ready_marker_without_request_for_changes_is_ignored() -> None:
    history = stage_history(pull_request(30, (5, READY)))
    assert history.stage == Stage.FIRST_REVIEW
    assert history.hours[Stage.FIRST_REVIEW] == 30


def test_rework_and_re_review_add_up_over_several_rounds() -> None:
    history = stage_history(
        pull_request(
            50,
            (10, CHANGES),
            (14, READY),
            (20, CHANGES),
            (22, READY),
            (30, APPROVED),
            merged=True,
        )
    )
    assert history.rounds == 2
    assert history.hours[Stage.REWORK] == 4 + 2
    assert history.hours[Stage.RE_REVIEW] == 6 + 8


def test_stages_of_a_merged_pull_request_add_up_to_its_age() -> None:
    history = stage_history(
        pull_request(40, (10, CHANGES), (15, READY), (30, APPROVED), merged=True)
    )
    assert sum(history.hours.values()) == 40


def test_comment_after_the_merge_is_ignored() -> None:
    history = stage_history(
        pull_request(20, (10, APPROVED), (30, CHANGES), merged=True)
    )
    assert history.stage == Stage.MERGE
    assert history.rounds == 0


# Stuck


def test_waiting_stage_is_stuck_after_the_limit() -> None:
    history = stage_history(pull_request(70, (5, CHANGES), (10, READY)))
    assert history.hours_in_stage == 60
    assert is_stuck_in_stage(history, 48)


def test_rework_is_never_stuck() -> None:
    history = stage_history(pull_request(70, (10, CHANGES)))
    assert not is_stuck_in_stage(history, 48)


# After the first review


def test_only_open_pull_requests_past_the_first_review_are_listed() -> None:
    histories = [
        stage_history(pull_request(10, number=1)),
        stage_history(pull_request(40, (30, CHANGES), number=2)),
        stage_history(pull_request(90, (85, APPROVED), number=3)),
        stage_history(pull_request(50, (20, APPROVED), merged=True, number=4)),
    ]
    later = after_first_review(histories)
    assert [h.pull_request.number for h in later] == [2, 3]


def test_count_later_stages_with_the_longest_time() -> None:
    later = after_first_review(
        [
            stage_history(pull_request(40, (30, CHANGES), number=1)),
            stage_history(pull_request(60, (30, CHANGES), number=2)),
            stage_history(pull_request(90, (85, APPROVED), number=3)),
        ]
    )
    counts = {s.stage: (s.count, s.longest_hours) for s in count_later_stages(later)}
    assert counts == {
        Stage.REWORK: (2, 30),
        Stage.RE_REVIEW: (0, None),
        Stage.MERGE: (1, 5),
    }


# Where the time went


def test_shares_cover_open_and_merged_pull_requests() -> None:
    histories = [
        stage_history(pull_request(20, (10, APPROVED), merged=True, created_ago=30)),
        stage_history(pull_request(30, (10, CHANGES), (20, READY))),
    ]
    times = {t.stage: t for t in time_in_window(histories, 14 * 24)}
    assert times[Stage.FIRST_REVIEW].hours == 20
    assert times[Stage.RE_REVIEW].hours == 10
    assert times[Stage.FIRST_REVIEW].share == pytest.approx(20 / 50)
    assert busiest_stage(list(times.values())) == Stage.FIRST_REVIEW


def test_time_before_the_window_is_not_counted() -> None:
    # Created 100 hours ago, approved after 90: only the last 24 hours count.
    history = stage_history(pull_request(100, (90, APPROVED)))
    times = {t.stage: t.hours for t in time_in_window([history], 24)}
    assert times[Stage.FIRST_REVIEW] == 14
    assert times[Stage.MERGE] == 10


def test_merged_before_the_window_adds_nothing() -> None:
    history = stage_history(
        pull_request(20, (10, APPROVED), merged=True, created_ago=50)
    )
    assert sum(t.hours for t in time_in_window([history], 24)) == 0


def test_no_busiest_stage_without_time() -> None:
    assert busiest_stage(time_in_window([], 24)) is None


# Data from Neo4j


class FakeDriver:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.params: dict[str, Any] = {}

    def execute_query(self, query: str, **params: Any) -> tuple[Any, None, None]:
        self.params = params
        return self.rows, None, None


def test_fetch_turns_comments_into_review_events() -> None:
    driver = FakeDriver(
        [
            {
                "number": 7,
                "title": "Fix",
                "author": "Ole",
                "reviewer": "Hans",
                "merged": False,
                "lines": 120,
                "age_hours": 30.0,
                "created_hours_ago": 30.0,
                "comments": [
                    {"hours": 10.0, "outcome": "CHANGES_REQUESTED", "body": "Fix it"},
                    {"hours": 12.0, "outcome": None, "body": "Thanks"},
                    {"hours": 15.0, "outcome": None, "body": "[READY_FOR_REVIEW] Done"},
                ],
            }
        ]
    )
    (pr,) = fetch_stage_pull_requests(driver, 14)  # type: ignore[arg-type]
    assert driver.params == {"days": 14}
    assert pr.events == (ReviewEvent(10.0, CHANGES), ReviewEvent(15.0, READY))
    assert stage_history(pr).stage == Stage.RE_REVIEW


# Seed data


def test_seed_shows_every_stage_and_varied_reviews() -> None:
    histories = seed_histories(datetime(2026, 12, 1, tzinfo=UTC))
    open_now = [h for h in histories if not h.merged]
    merged = [h for h in histories if h.merged]
    assert {h.stage for h in open_now} == set(Stage)
    assert {h.rounds for h in merged} >= {0, 1, 2}
    assert len({h.hours[Stage.FIRST_REVIEW] for h in merged}) > 1
