"""Streamlit section showing pull requests that wait for review."""

from collections.abc import Callable

import streamlit as st

from flaskehals.bottlenecks import (
    ReviewerQueue,
    WaitingPullRequest,
    format_waiting,
    is_stuck,
    load_stuck_hours,
    reviewer_queues,
)
from flaskehals.db import DataStoreError
from flaskehals.developer_scoring import DeveloperProfile
from flaskehals.llm_recommendation import Complete
from flaskehals.reviewer_chat import ChatData
from flaskehals.reviewer_chat_view import ChangeReviewer, render_reviewer_chat
from flaskehals.stuck_suggestions import Suggestion, suggest_all

NONE_WAITING_MESSAGE = "No pull requests are waiting for review."
WAITING_NOTE = "Open pull requests that are not drafts and have no review outcome yet."
STUCK_NOTE = "Waiting longer than {hours:g} hours (STUCK_PR_HOURS)."
LONGEST_NOTE = "Waiting time counts from when the pull request was created."

WaitingLoader = Callable[[], list[WaitingPullRequest]]
ProfileLoader = Callable[[], list[DeveloperProfile]]


def render_bottlenecks(
    load: WaitingLoader,
    load_profiles: ProfileLoader,
    complete: Complete | None,
    change: ChangeReviewer | None,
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
    st.dataframe(
        [_waiting_row(pr, suggestions.get(pr.number)) for pr in waiting],
        hide_index=True,
    )
    queues = reviewer_queues(waiting, stuck_hours)
    if queues:
        st.markdown("**Review queue per reviewer**")
        st.dataframe([_queue_row(queue) for queue in queues], hide_index=True)
    data = ChatData(waiting, queues, profiles, stuck_hours)
    render_reviewer_chat(data, complete, change)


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


def _waiting_row(
    pr: WaitingPullRequest, suggestion: Suggestion | None
) -> dict[str, object]:
    return {
        "#": pr.number,
        "Title": pr.title,
        "Waiting": format_waiting(pr.waiting_hours),
        "Reviewer": pr.reviewer or "No reviewer",
        "Author": pr.author or "-",
        "Suggestion": suggestion.text if suggestion else "",
    }


def _queue_row(queue: ReviewerQueue) -> dict[str, object]:
    return {
        "Reviewer": queue.reviewer,
        "Waiting": queue.waiting,
        "Longest wait": format_waiting(queue.longest_hours),
        "Note": "Has stuck pull requests" if queue.has_stuck else "",
    }
