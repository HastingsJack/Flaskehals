"""Streamlit charts for the dashboard: PR and task status in the time window."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from flaskehals.domain.errors import DataStoreError
from flaskehals.domain.pr_status import PullRequestStatus
from flaskehals.domain.status_overview import (
    FINISHED,
    NOT_STARTED,
    OPEN_PR,
    ReviewSummary,
    StatusOverview,
)
from flaskehals.domain.time_window import WINDOW_DAYS

ALL_DEVELOPERS = "All developers"
WINDOW_NOTE = f"Figures cover the last {WINDOW_DAYS} days."
OPEN_PRS_NOTE = "Open pull requests that are not drafts, right now."
NEEDS_REVIEW_NOTE = (
    "Open pull requests with a reviewer that has not approved or requested changes."
)
MERGED_NOTE = "Pull requests merged inside the time window."
AVG_NOTE = (
    "Average time from creation to merge, for pull requests merged inside the window."
)
NO_TASKS_MESSAGE = f"No tasks in the last {WINDOW_DAYS} days."
NO_ACTIVITY_MESSAGE = f"No activity in the last {WINDOW_DAYS} days."

# GitHub's status colours, as hex because charts do not take badge colour names.
STATUS_HEX = {
    PullRequestStatus.DRAFT: "#6e7781",
    PullRequestStatus.OPEN: "#1a7f37",
    PullRequestStatus.MERGED: "#8250df",
    PullRequestStatus.CLOSED: "#cf222e",
}
# The secondary background colour of the theme in .streamlit/config.toml.
CHART_BACKGROUND = "#E8F1FC"
# Padding is a dict because Streamlit's chart code adds keys to it.
CHART_FRAME = {
    "background": CHART_BACKGROUND,
    "height": 260,
    "padding": {"left": 16, "right": 16, "top": 16, "bottom": 16},
    "view": {"stroke": None},
}
TASK_PROGRESS_HEX = {
    NOT_STARTED: "#6e7781",
    OPEN_PR: "#1a7f37",
    FINISHED: "#8250df",
}
ACTIVITY_HEX = "#8250df"

OverviewLoader = Callable[[str | None], StatusOverview]


def render_status_charts(developer_names: list[str], load: OverviewLoader) -> None:
    st.caption(WINDOW_NOTE)
    choice = st.selectbox(
        "Developer", [ALL_DEVELOPERS, *developer_names], key="chart_developer"
    )
    developer = None if choice == ALL_DEVELOPERS else choice
    try:
        overview = load(developer)
    except DataStoreError as exc:
        st.error(str(exc))
        return

    if developer is not None and not overview.has_activity:
        st.info(NO_ACTIVITY_MESSAGE)

    _summary_cards(overview.summary)

    left, right = st.columns(2)
    with left:
        _status_chart(
            f"Pull requests per status ({overview.total_pull_requests} total)",
            overview.pull_requests,
        )
    with right:
        _task_chart(overview.tasks, overview.total_tasks)
    if developer is not None:
        _status_chart(f"Review assignments for {developer}", overview.reviews)
        _activity_chart(developer, overview)


def _summary_cards(summary: ReviewSummary) -> None:
    cards = st.columns(4)
    cards[0].metric("Open PRs", summary.open_pull_requests, help=OPEN_PRS_NOTE)
    cards[1].metric("Needs review", summary.needs_review, help=NEEDS_REVIEW_NOTE)
    cards[2].metric("Merged", summary.merged, help=MERGED_NOTE)
    average = summary.avg_hours_to_merge
    cards[3].metric(
        "Avg. time to merge",
        "-" if average is None else f"{average:.1f}h",
        help=AVG_NOTE,
    )


def _color(
    field: str, names: list[str], colors: list[str], **options: object
) -> dict[str, object]:
    scale = {"domain": names, "range": colors}
    return {"field": field, "type": "nominal", "scale": scale, **options}


def _status_chart(title: str, counts: dict[PullRequestStatus, int]) -> None:
    st.markdown(f"**{title}**")
    data = [{"Status": s.value, "Count": n} for s, n in counts.items()]
    st.vega_lite_chart(
        data,
        {
            **CHART_FRAME,
            "mark": "bar",
            "encoding": {
                # The statuses keep their given order instead of being sorted.
                "x": {"field": "Status", "type": "nominal", "sort": None},
                "y": {
                    "field": "Count",
                    "type": "quantitative",
                    "axis": {"tickMinStep": 1},
                },
                "color": _color(
                    "Status",
                    [s.value for s in counts],
                    [STATUS_HEX[s] for s in counts],
                    legend=None,
                ),
            },
        },
    )


def _task_chart(counts: dict[str, int], total: int) -> None:
    st.markdown(f"**Task progress ({total} total)**")
    if total == 0:
        st.info(NO_TASKS_MESSAGE)
        return
    labels = [f"{progress} ({count})" for progress, count in counts.items()]
    data = [{"Progress": lb, "Tasks": n} for lb, n in zip(labels, counts.values())]
    st.vega_lite_chart(
        data,
        {
            **CHART_FRAME,
            "mark": {"type": "arc", "innerRadius": 50},
            "encoding": {
                "theta": {"field": "Tasks", "type": "quantitative"},
                # The legend names every slice with its number, so colour is not
                # the only way to tell them apart. At the bottom, a side legend
                # pushes the pie off centre.
                "color": _color(
                    "Progress",
                    labels,
                    [TASK_PROGRESS_HEX[p] for p in counts],
                    legend={"orient": "bottom", "direction": "horizontal"},
                ),
            },
        },
    )


def _activity_chart(developer: str, overview: StatusOverview) -> None:
    st.markdown(f"**Pull requests merged per day by {developer}**")
    frame = pd.DataFrame(
        {
            "Day": list(overview.merged_per_day),
            "Merged": list(overview.merged_per_day.values()),
        }
    )
    st.bar_chart(frame, x="Day", y="Merged", color=ACTIVITY_HEX)
