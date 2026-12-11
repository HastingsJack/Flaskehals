"""Streamlit section showing pull requests that wait for review."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from flaskehals.domain.bottlenecks import (
    ReviewerQueue,
    WaitingPullRequest,
    format_waiting,
    is_stuck,
    load_stuck_hours,
    reviewer_queues,
)
from flaskehals.domain.developer_scoring import DeveloperProfile
from flaskehals.domain.errors import DataStoreError
from flaskehals.domain.pr_status import PullRequestStatus
from flaskehals.domain.pull_request_size import size_text
from flaskehals.domain.reviewer_chat import ChatData
from flaskehals.domain.stuck_suggestions import Suggestion, suggest_all
from flaskehals.frontend.agent_review_view import (
    RunAgents,
    agent_cell_styles,
    agent_columns,
    render_agent_review,
)
from flaskehals.frontend.reviewer_chat_view import ChangeReviewer, render_reviewer_chat
from flaskehals.frontend.status_charts import CHART_FRAME, STATUS_HEX
from flaskehals.services.llm_recommendation import Complete

NONE_WAITING_MESSAGE = "No pull requests are waiting for review."
WAITING_NOTE = "Open pull requests that are not drafts and have no review outcome yet."
STUCK_NOTE = "Waiting longer than {hours:g} hours (STUCK_PR_HOURS)."
LONGEST_NOTE = "Waiting time counts from when the pull request was created."
# GitHub's grey and red, the same as the status charts use.
QUEUE_HEX = STATUS_HEX[PullRequestStatus.DRAFT]
STUCK_HEX = STATUS_HEX[PullRequestStatus.CLOSED]

# Pixels per reviewer: room for the bar and the name next to it.
QUEUE_BAR_STEP = 44

WaitingLoader = Callable[[], list[WaitingPullRequest]]
ProfileLoader = Callable[[], list[DeveloperProfile]]


def render_bottlenecks(
    load: WaitingLoader,
    load_profiles: ProfileLoader,
    complete: Complete | None,
    change: ChangeReviewer | None,
    run_agents: RunAgents,
    agent_missing_settings: list[str],
) -> None:
    st.subheader("Review bottlenecks")
    try:
        waiting = load()
        profiles = load_profiles()
    except DataStoreError as exc:
        st.error(str(exc))
        return
    if not waiting:
        st.info(NONE_WAITING_MESSAGE)
        return

    stuck_hours = load_stuck_hours()
    _cards(waiting, stuck_hours)
    st.markdown("**Waiting for review**")
    suggestions = suggest_all(profiles, waiting, stuck_hours)
    _waiting_table(waiting, suggestions)
    render_agent_review(waiting, run_agents, agent_missing_settings)
    queues = reviewer_queues(waiting, stuck_hours)
    data = ChatData(waiting, queues, profiles, stuck_hours)
    render_reviewer_chat(data, complete, change)
    if queues:
        st.markdown("**Review queue per reviewer**")
        _queue_chart(queues, stuck_hours)


def _cards(waiting: list[WaitingPullRequest], stuck_hours: float) -> None:
    cards = st.columns(3)
    cards[0].metric("Waiting for review", len(waiting), help=WAITING_NOTE)
    cards[1].metric(
        "Stuck",
        sum(is_stuck(pr, stuck_hours) for pr in waiting),
        help=STUCK_NOTE.format(hours=stuck_hours),
    )
    cards[2].metric(
        "Longest wait", format_waiting(waiting[0].waiting_hours), help=LONGEST_NOTE
    )


def _waiting_table(
    waiting: list[WaitingPullRequest], suggestions: dict[int, Suggestion]
) -> None:
    table = pd.DataFrame(
        [_waiting_row(pr, suggestions.get(pr.number)) for pr in waiting]
    )
    styles = pd.DataFrame([agent_cell_styles(pr) for pr in waiting])
    st.dataframe(
        table.style.apply(lambda _: styles, axis=None, subset=list(styles.columns)),
        hide_index=True,
        # Long titles would otherwise push the other columns out of view.
        column_config={"Title": st.column_config.TextColumn(width="medium")},
    )


def _waiting_row(
    pr: WaitingPullRequest, suggestion: Suggestion | None
) -> dict[str, object]:
    return {
        "#": pr.number,
        "Title": pr.title,
        "Waiting": format_waiting(pr.waiting_hours),
        "Size": size_text(pr.lines),
        "Reviewer": pr.reviewer or "No reviewer",
        "Author": pr.author or "-",
        "Suggested reviewer": suggestion.text if suggestion else "",
        **agent_columns(pr),
    }


def _queue_chart(queues: list[ReviewerQueue], stuck_hours: float) -> None:
    data = [_queue_point(queue) for queue in queues]
    longest = max(stuck_hours, *(queue.longest_hours for queue in queues))
    # Extra room on the right so the text after the longest bar is not cut off.
    x_scale = {"domain": [0, longest * 1.6], "nice": False}
    # Streamlit's theme hides labels it thinks overlap, which drops reviewer
    # names; every bar is tall enough for its own name, so show them all.
    y = {
        "field": "Reviewer",
        "type": "nominal",
        "sort": None,
        "title": None,
        "axis": {"labelOverlap": False, "labelFlush": False},
    }
    st.vega_lite_chart(
        spec={
            **CHART_FRAME,
            # A fixed band per reviewer: the chart grows with the number of
            # reviewers, so the names never have to share too little space.
            "height": {"step": QUEUE_BAR_STEP},
            "layer": [
                {
                    "data": {"values": data},
                    "mark": {"type": "bar", "cornerRadiusEnd": 4},
                    "encoding": {
                        "y": y,
                        "x": {
                            "field": "Hours",
                            "type": "quantitative",
                            "title": "Longest wait (hours)",
                            "scale": x_scale,
                        },
                        "color": {
                            "field": "Stuck",
                            "type": "nominal",
                            "scale": {
                                "domain": [True, False],
                                "range": [STUCK_HEX, QUEUE_HEX],
                            },
                            "legend": None,
                        },
                        "tooltip": [
                            {"field": "Reviewer"},
                            {"field": "Waiting", "title": "Waiting PRs"},
                            {"field": "Longest wait"},
                        ],
                    },
                },
                {
                    "data": {"values": data},
                    "mark": {"type": "text", "align": "left", "dx": 6},
                    "encoding": {
                        "y": y,
                        "x": {"field": "Hours", "type": "quantitative"},
                        "text": {"field": "Label"},
                    },
                },
                {
                    "data": {"values": [{"Hours": stuck_hours}]},
                    "mark": {"type": "rule", "strokeDash": [4, 4]},
                    "encoding": {"x": {"field": "Hours", "type": "quantitative"}},
                },
                {
                    "data": {"values": [{"Hours": stuck_hours}]},
                    "mark": {"type": "text", "align": "left", "dx": 4, "y": -8},
                    "encoding": {
                        "x": {"field": "Hours", "type": "quantitative"},
                        "text": {"value": f"Stuck limit ({stuck_hours:g}h)"},
                    },
                },
            ],
        },
    )


def _queue_point(queue: ReviewerQueue) -> dict[str, object]:
    # Hours, like the x axis and the stuck limit, so the label matches the scale.
    wait = f"{queue.longest_hours:.0f}h"
    prs = f"{queue.waiting} PR" if queue.waiting == 1 else f"{queue.waiting} PRs"
    return {
        "Reviewer": queue.reviewer,
        "Hours": queue.longest_hours,
        "Waiting": queue.waiting,
        "Longest wait": wait,
        "Stuck": queue.has_stuck,
        "Label": f"{prs} · {wait}",
    }
