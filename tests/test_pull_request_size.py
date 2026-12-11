"""Scenarios from features/dashboard/pull-request-size.feature."""

from datetime import UTC, datetime

import pytest

from flaskehals.domain.pull_request_size import SizeGroup, size_group, size_text
from flaskehals.repositories.bottlenecks import fetch_waiting_pull_requests
from flaskehals.seed_data import build_seed_data


@pytest.mark.parametrize(
    ("additions", "deletions", "group"),
    [
        (60, 39, SizeGroup.SMALL),
        (80, 20, SizeGroup.MEDIUM),
        (300, 99, SizeGroup.MEDIUM),
        (320, 80, SizeGroup.LARGE),
    ],
)
def test_pull_request_is_put_in_a_size_group(
    additions: int, deletions: int, group: SizeGroup
) -> None:
    assert size_group(additions + deletions) == group


def test_large_pull_request_is_marked_in_text() -> None:
    assert size_text(520) == "520 lines · Large"
    assert size_text(80) == "80 lines"


def test_waiting_list_reads_the_size() -> None:
    class FakeDriver:
        def execute_query(self, query: str):
            return (
                [
                    {
                        "number": 1,
                        "title": "PR",
                        "author": "Ole",
                        "reviewer": None,
                        "waiting_hours": 5,
                        "seeded": False,
                        "lines": 520,
                    }
                ],
                None,
                None,
            )

    (pr,) = fetch_waiting_pull_requests(FakeDriver())  # type: ignore[arg-type]
    assert pr.lines == 520


def test_seed_has_a_large_waiting_pull_request() -> None:
    waiting = [
        pr
        for pr in build_seed_data(datetime(2026, 12, 1, tzinfo=UTC)).pull_requests
        if pr.is_waiting
    ]
    assert any(
        size_group(pr.additions + pr.deletions) == SizeGroup.LARGE for pr in waiting
    )
