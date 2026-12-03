"""Scenarios from features/dashboard/pr-task-status-dashboard.feature."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from conftest import TEST_PASSWORD, TEST_USERNAME
from neo4j.exceptions import ServiceUnavailable
from streamlit.testing.v1 import AppTest

from flaskehals.developers import DeveloperOverview
from flaskehals.pr_status import PullRequestStatus
from flaskehals.status_overview import (
    StatusOverview,
    count_statuses,
    count_task_progress,
    fetch_status_overview,
)

APP_PATH = str(Path(__file__).parents[1] / "src" / "flaskehals" / "app.py")
PEOPLE = [
    DeveloperOverview("Hans", None, 0, 0, 0),
    DeveloperOverview("Karen", None, 0, 0, 0),
]

pytestmark = pytest.mark.usefixtures("auth_env", "neo4j_env")


ZERO_SUMMARY = {
    "open_pull_requests": 0,
    "needs_review": 0,
    "merged": 0,
    "avg_hours_to_merge": None,
}


class FakeRecord:
    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    def data(self) -> dict[str, Any]:
        return self._data


class FakeDriver:
    """Answers each query by a keyword in it, and remembers the parameters."""

    def __init__(self, answers: dict[str, list[dict[str, Any]]]) -> None:
        self.answers = {"AS avg_hours_to_merge": [ZERO_SUMMARY], **answers}
        self.params: list[dict[str, Any]] = []
        self.queries: list[str] = []

    def execute_query(
        self, query: str, params: dict[str, Any]
    ) -> tuple[Any, None, None]:
        self.params.append(params)
        self.queries.append(query)
        for keyword, rows in self.answers.items():
            if keyword in query:
                return [FakeRecord(r) for r in rows], None, None
        return [], None, None


def open_dashboard(
    monkeypatch: pytest.MonkeyPatch,
    overview: StatusOverview | None = None,
    calls: list[tuple[int, str | None]] | None = None,
) -> AppTest:
    empty = count_statuses([])

    def fake_fetch(driver: object, days: int, developer: str | None) -> StatusOverview:
        if calls is not None:
            calls.append((days, developer))
        return overview or StatusOverview(empty, {}, empty, {})

    monkeypatch.setattr("flaskehals.status_overview.fetch_status_overview", fake_fetch)
    monkeypatch.setattr(
        "flaskehals.developers.fetch_developer_overview", lambda *a: PEOPLE
    )
    at = AppTest.from_file(APP_PATH).run()
    at.text_input(key="login_username").input(TEST_USERNAME)
    at.text_input(key="login_password").input(TEST_PASSWORD)
    at.button[0].click().run()
    assert not at.exception
    return at


def chart_titles(at: AppTest) -> list[str]:
    return [
        m.value
        for m in at.markdown
        if m.value.startswith("**") and (" per " in m.value or "progress" in m.value)
    ]


# Time window slider


def test_slider_defaults_to_30_days_within_1_to_30(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slider = open_dashboard(monkeypatch).slider(key="window_days")
    assert (slider.value, slider.min, slider.max) == (30, 1, 30)


def test_slider_sets_the_window_for_every_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[int, str | None]] = []
    at = open_dashboard(monkeypatch, calls=calls)
    at.slider(key="window_days").set_value(7).run()
    assert calls[-1] == (7, None)


def test_only_items_inside_the_window_are_requested() -> None:
    driver = FakeDriver({})
    fetch_status_overview(driver, 7, None)  # type: ignore[arg-type]
    assert {p["days"] for p in driver.params} == {7}


@pytest.mark.parametrize("days", [0, 31])
def test_window_outside_1_to_30_days_is_rejected(days: int) -> None:
    with pytest.raises(ValueError):
        fetch_status_overview(FakeDriver({}), days, None)  # type: ignore[arg-type]


# Status charts


def test_status_counts_include_every_status_even_when_zero() -> None:
    counts = count_statuses([{"state": "open", "draft": False, "merged": False}])
    assert counts == {
        PullRequestStatus.DRAFT: 0,
        PullRequestStatus.OPEN: 1,
        PullRequestStatus.MERGED: 0,
        PullRequestStatus.CLOSED: 0,
    }


def test_charts_show_totals_that_match_the_bars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    overview = StatusOverview(
        count_statuses(
            [
                {"state": "open", "draft": False, "merged": False},
                {"state": "closed", "draft": False, "merged": True},
            ]
        ),
        {"Not started": 1, "Open PR": 1, "Finished": 1},
        count_statuses([]),
        {},
    )
    at = open_dashboard(monkeypatch, overview)
    assert chart_titles(at) == [
        "**Pull requests per status (2 total)**",
        "**Task progress (3 total)**",
    ]


def test_fetch_counts_tasks_and_pull_requests_from_neo4j() -> None:
    driver = FakeDriver(
        {
            "MATCH (p:PullRequest)": [
                {"state": "open", "draft": True, "merged": False}
            ],
            "MATCH (t:Task)": [{"pull_requests": []}] * 4,
        }
    )
    overview = fetch_status_overview(driver, 30, None)  # type: ignore[arg-type]
    assert overview.pull_requests[PullRequestStatus.DRAFT] == 1
    assert overview.tasks == {"Not started": 4, "Open PR": 0, "Finished": 0}
    assert overview.merged_per_day == {}  # no developer, no activity chart


# Developer filter


def test_all_developers_is_the_default_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    at = open_dashboard(monkeypatch)
    assert at.selectbox(key="chart_developer").value == "All developers"
    assert at.selectbox(key="chart_developer").options == [
        "All developers",
        "Hans",
        "Karen",
    ]


def test_selecting_a_developer_filters_and_adds_developer_charts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[int, str | None]] = []
    at = open_dashboard(monkeypatch, calls=calls)
    at.selectbox(key="chart_developer").select("Hans").run()
    assert calls[-1] == (30, "Hans")
    assert "**Pull requests merged per day by Hans**" in [m.value for m in at.markdown]
    assert "**Review assignments for Hans**" in [m.value for m in at.markdown]


def test_clearing_the_filter_includes_everyone_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[int, str | None]] = []
    at = open_dashboard(monkeypatch, calls=calls)
    at.selectbox(key="chart_developer").select("Hans").run()
    at.selectbox(key="chart_developer").select("All developers").run()
    assert calls[-1] == (30, None)


def test_merged_per_day_covers_the_window_with_zeros() -> None:
    today = datetime.now(UTC).date()
    two_days_ago = today - timedelta(days=2)
    driver = FakeDriver(
        {"toString(date(": [{"day": two_days_ago.isoformat(), "count": 3}]}
    )
    overview = fetch_status_overview(driver, 14, "Hans")  # type: ignore[arg-type]
    assert len(overview.merged_per_day) == 14
    assert overview.merged_per_day[two_days_ago] == 3
    assert overview.merged_per_day[today] == 0
    assert min(overview.merged_per_day) == today - timedelta(days=13)


def test_developer_without_activity_shows_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty = count_statuses([])
    zeros: dict[date, int] = {datetime.now(UTC).date(): 0}
    at = open_dashboard(monkeypatch, StatusOverview(empty, {}, empty, zeros))
    message = "No activity in the selected period."
    assert message not in [i.value for i in at.info]
    at.selectbox(key="chart_developer").select("Karen").run()
    assert message in [i.value for i in at.info]


# Robustness


def test_charts_are_above_the_developer_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    at = open_dashboard(monkeypatch)
    values = [m.value for m in at.markdown]
    assert values.index("**Pull requests per status (0 total)**") < values.index(
        "**Hans**"
    )


def test_neo4j_failure_shows_error_instead_of_charts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(driver: object, days: int, developer: str | None) -> StatusOverview:
        raise ServiceUnavailable("secret internal detail")

    monkeypatch.setattr(
        "flaskehals.developers.fetch_developer_overview", lambda *a: PEOPLE
    )
    monkeypatch.setattr("flaskehals.status_overview.fetch_status_overview", boom)
    at = AppTest.from_file(APP_PATH).run()
    at.text_input(key="login_username").input(TEST_USERNAME)
    at.text_input(key="login_password").input(TEST_PASSWORD)
    at.button[0].click().run()
    assert any("Neo4j" in e.value for e in at.error)
    assert not any("secret" in e.value for e in at.error)
    assert not chart_titles(at)


# Task progress pie chart (features/dashboard/task-progress-chart.feature)

OPEN = {"state": "open", "draft": False, "merged": False}
DRAFT = {"state": "open", "draft": True, "merged": False}
MERGED = {"state": "closed", "draft": False, "merged": True}
CLOSED = {"state": "closed", "draft": False, "merged": False}


def progress(*pull_requests: dict[str, object]) -> dict[str, int]:
    task: dict[str, object] = {"pull_requests": list(pull_requests)}
    return count_task_progress([task])


def test_task_without_pull_request_is_not_started() -> None:
    assert progress()["Not started"] == 1


@pytest.mark.parametrize("pull_request", [OPEN, DRAFT])
def test_task_with_open_or_draft_pull_request_is_in_progress(
    pull_request: dict[str, object],
) -> None:
    assert progress(pull_request)["Open PR"] == 1


@pytest.mark.parametrize("pull_request", [MERGED, CLOSED])
def test_task_with_only_merged_or_closed_pull_requests_is_finished(
    pull_request: dict[str, object],
) -> None:
    assert progress(pull_request, MERGED)["Finished"] == 1


def test_open_pull_request_wins_over_finished_ones() -> None:
    assert progress(MERGED, OPEN) == {"Not started": 0, "Open PR": 1, "Finished": 0}


def test_progress_slices_add_up_to_all_tasks() -> None:
    tasks: list[dict[str, object]] = [
        {"pull_requests": prs} for prs in ([], [OPEN], [MERGED], [])
    ]
    counts = count_task_progress(tasks)
    assert counts == {"Not started": 2, "Open PR": 1, "Finished": 1}
    assert sum(counts.values()) == len(tasks)


def test_no_tasks_gives_zero_in_every_slice() -> None:
    assert count_task_progress([]) == {"Not started": 0, "Open PR": 0, "Finished": 0}
