"""Streamlit sections showing pull requests after their first review, and where
the time went. See features/dashboard/review-stages.feature.
"""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from flaskehals.domain.bottlenecks import format_waiting, load_stuck_hours
from flaskehals.domain.errors import DataStoreError
from flaskehals.domain.pull_request_size import size_text
from flaskehals.domain.review_stages import (
    StageHistory,
    StagePullRequest,
    after_first_review,
    busiest_stage,
    count_later_stages,
    is_stuck_in_stage,
    stage_history,
    time_in_window,
)
from flaskehals.domain.time_window import WINDOW_DAYS

NONE_LATER_MESSAGE = "No open pull requests are past their first review."
NO_TIME_MESSAGE = f"No pull requests were in review in the last {WINDOW_DAYS} days."
LATER_NOTE = (
    "Pull requests waiting for their first review are in the waiting list above."
)
STUCK_TEXT = "Stuck"

StageLoader = Callable[[], list[StagePullRequest]]


def render_review_flow(load: StageLoader) -> None:
    try:
        histories = [stage_history(pr) for pr in load()]
    except DataStoreError as exc:
        st.error(str(exc))
        return
    _after_first_review(after_first_review(histories))
    _where_the_time_went(histories)


def _after_first_review(later: list[StageHistory]) -> None:
    st.subheader("After the first review")
    st.caption(LATER_NOTE)
    cards = st.columns(3)
    for card, stage in zip(cards, count_later_stages(later)):
        longest = stage.longest_hours
        card.metric(stage.stage.value, stage.count)
        card.caption("-" if longest is None else f"Longest: {format_waiting(longest)}")
    if not later:
        st.info(NONE_LATER_MESSAGE)
        return
    stuck_hours = load_stuck_hours()
    st.dataframe(
        pd.DataFrame([_later_row(h, stuck_hours) for h in later]),
        hide_index=True,
        column_config={"Title": st.column_config.TextColumn(width="medium")},
    )


def _later_row(history: StageHistory, stuck_hours: float) -> dict[str, object]:
    pr = history.pull_request
    in_stage = format_waiting(history.hours_in_stage)
    if is_stuck_in_stage(history, stuck_hours):
        in_stage += f" · {STUCK_TEXT}"
    return {
        "#": pr.number,
        "Title": pr.title,
        "Stage": history.stage.value,
        "In stage": in_stage,
        "Rounds": history.rounds,
        "Size": size_text(pr.lines),
        "Author": pr.author or "-",
        "Reviewer": pr.reviewer or "No reviewer",
    }


def _where_the_time_went(histories: list[StageHistory]) -> None:
    st.subheader(f"Where the time went (last {WINDOW_DAYS} days)")
    times = time_in_window(histories, WINDOW_DAYS * 24)
    total = sum(t.hours for t in times)
    if total == 0:
        st.info(NO_TIME_MESSAGE)
        return
    busiest = busiest_stage(times)
    if busiest is not None:
        st.markdown(f"Most time is spent **{busiest.value}**.")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Stage": t.stage.value,
                    "Share of time": round(t.share * 100, 1),
                    "Hours": round(t.hours),
                }
                for t in times
            ]
        ),
        hide_index=True,
        column_config={
            "Share of time": st.column_config.ProgressColumn(
                format="%.1f%%", min_value=0, max_value=100
            ),
        },
    )
