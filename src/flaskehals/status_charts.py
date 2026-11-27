"""Streamlit charts for the dashboard: PR and task status per time window."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from flaskehals.db import DataStoreError
from flaskehals.pr_status import PullRequestStatus
from flaskehals.status_overview import MAX_DAYS, MIN_DAYS, StatusOverview

ALL_DEVELOPERS = "All developers"
NO_ACTIVITY_MESSAGE = "No activity in the selected period."

# GitHub's status colours, as hex because charts do not take badge colour names.
STATUS_HEX = {
    PullRequestStatus.DRAFT: "#6e7781",
    PullRequestStatus.OPEN: "#1a7f37",
    PullRequestStatus.MERGED: "#8250df",
    PullRequestStatus.CLOSED: "#cf222e",
}
TASK_HEX = "#6e7781"
ACTIVITY_HEX = "#8250df"

OverviewLoader = Callable[[int, str | None], StatusOverview]


def render_status_charts(developer_names: list[str], load: OverviewLoader) -> None:
    days = st.slider(
        "Time window (days)", MIN_DAYS, MAX_DAYS, MAX_DAYS, key="window_days"
    )
    choice = st.selectbox(
        "Developer", [ALL_DEVELOPERS, *developer_names], key="chart_developer"
    )
    developer = None if choice == ALL_DEVELOPERS else choice
    try:
        overview = load(days, developer)
    except DataStoreError as exc:
        st.error(str(exc))
        return

    if developer is not None and not overview.has_activity:
        st.info(NO_ACTIVITY_MESSAGE)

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


def _status_chart(title: str, counts: dict[PullRequestStatus, int]) -> None:
    st.markdown(f"**{title}**")
    frame = pd.DataFrame(
        {
            "Status": [s.value for s in counts],
            "Count": list(counts.values()),
            # A column of hex values makes Streamlit use them as the bar colours.
            "Colour": [STATUS_HEX[s] for s in counts],
        }
    )
    st.bar_chart(frame, x="Status", y="Count", color="Colour", sort=False)


def _task_chart(counts: dict[str, int], total: int) -> None:
    st.markdown(f"**Tasks per status ({total} total)**")
    frame = pd.DataFrame(
        {"Status": [s.capitalize() for s in counts], "Count": list(counts.values())}
    )
    st.bar_chart(frame, x="Status", y="Count", color=TASK_HEX)


def _activity_chart(developer: str, overview: StatusOverview) -> None:
    st.markdown(f"**Pull requests merged per day by {developer}**")
    frame = pd.DataFrame(
        {
            "Day": list(overview.merged_per_day),
            "Merged": list(overview.merged_per_day.values()),
        }
    )
    st.bar_chart(frame, x="Day", y="Merged", color=ACTIVITY_HEX)
