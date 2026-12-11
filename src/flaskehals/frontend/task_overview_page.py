"""Streamlit page listing the approved tasks, with search and re-assignment."""

import re
from collections.abc import Sequence

import streamlit as st

from flaskehals.domain.developer_scoring import AssignmentResult
from flaskehals.domain.errors import DataStoreError
from flaskehals.domain.models import Task
from flaskehals.domain.pr_status import PullRequestStatus, is_finished, summarise
from flaskehals.domain.reviewer_recommendation import ReviewerRecommendation
from flaskehals.domain.task_numbers import format_task_number
from flaskehals.domain.task_search import MAX_QUERY_LENGTH, search_tasks, validate_query
from flaskehals.frontend.layout import button_row
from flaskehals.frontend.score_view import render_recommendation, render_result
from flaskehals.services import backend

SEARCH_KEY = "task_search"
REASSIGN_TASK_KEY = "reassign_task_id"
REASSIGN_DEVELOPER_KEY = "reassign_developer"
REASSIGN_RESULT_KEY = "reassign_result"
REASSIGN_ERROR_KEY = "reassign_error"
REASSIGN_NOTICE_KEY = "reassign_notice"
REVIEWER_TASK_KEY = "reassign_reviewer_for"  # "<task id>:<pull request number>"
REVIEWER_SELECT_KEY = "reassign_reviewer"
REVIEWER_RESULT_KEY = "reassign_reviewer_result"
REVIEWER_ERROR_KEY = "reassign_reviewer_error"

NO_TASKS_MESSAGE = "No approved tasks yet."
NO_MATCH_MESSAGE = "No task found."
REASSIGNED_MESSAGE = "Task '{title}' re-assigned from {old} to {new}."
LABELS_NOT_UPDATED_MESSAGE = (
    " The pull request labels were not updated on GitHub: GitHub is not "
    "configured (set GITHUB_TOKEN and GITHUB_REPOSITORY)."
)
REVIEWER_REASSIGNED_MESSAGE = (
    "Reviewer of pull request #{number} changed from {old} to {new}."
)
GITHUB_NOT_CONFIGURED_MESSAGE = (
    "Reviewers cannot be changed: GitHub is not configured "
    "(set GITHUB_TOKEN and GITHUB_REPOSITORY)."
)


# GitHub's colours, as Streamlit colour names (GitHub's purple is "violet").
# Shown as filled badges so they stay readable in light and dark themes.
STATUS_COLOURS = {
    PullRequestStatus.OPEN: "green",
    PullRequestStatus.DRAFT: "gray",
    PullRequestStatus.MERGED: "violet",
    PullRequestStatus.CLOSED: "red",
    PullRequestStatus.NO_PR: "gray",
}

_MARKDOWN_SPECIAL = re.compile(r"([\\`*_\[\]()#~<>$:|])")


def escape_markdown(text: str) -> str:
    """Stop user-supplied text being read as markup in a Streamlit label."""
    return _MARKDOWN_SPECIAL.sub(r"\\\1", text)


def _badge(text: str, colour: str) -> str:
    return f":{colour}-badge[{escape_markdown(f'[{text}]')}]"


def format_status(status: PullRequestStatus, count: int) -> str:
    """The coloured ``[Status]`` text shown at the end of a task title."""
    text = status.value if count < 2 else f"{status.value} ({count})"
    return _badge(text, STATUS_COLOURS[status])


def format_task_status(task_status: str) -> str:
    """Badge for a task with no pull request: the task's own stored status."""
    return _badge(task_status.strip().capitalize() or "Unknown", "gray")


def _label(task: Task) -> str:
    """Display name: the task number (if any) followed by the title."""
    if task.number is None:
        return task.title
    return f"{format_task_number(task.number)} - {task.title}"


def expander_title(task: Task) -> str:
    """Expander title: ``Task-1 - title - developer [Status]``, status coloured.

    The status is the pull request status; a task without a pull request shows
    its own stored status (e.g. ``approved``), so a status is always shown.
    """
    assignee = task.assigned_developer or "unassigned"
    status, count = summarise(task.pull_request_statuses)
    text = escape_markdown(f"{_label(task)} - {assignee}")
    if status is PullRequestStatus.NO_PR:
        return f"{text} {format_task_status(task.status)}"
    return f"{text} {format_status(status, count)}"


def _date(timestamp: str) -> str:
    """The date part of an ISO timestamp (the time is not shown)."""
    return timestamp[:10]


def _history_line(name: str, assigned_at: str, unassigned_at: str) -> None:
    st.markdown(f"- {name}: {_date(assigned_at)} to {_date(unassigned_at)}")


def _open_reassignment(task: Task, reviews: Sequence[ReviewerRecommendation]) -> None:
    _close_reassignment()
    # Who reviews the task's open pull requests: the model is nudged to prefer
    # a developer who would not review their own code. Not enforced.
    reviewers = [rec.reviewer for rec in _open_reviews(reviews) if rec.reviewer]
    result = backend.recommend(
        task.title,
        task.specification,
        task.assigned_developer,
        reviewers=reviewers,
    )
    st.session_state[REASSIGN_TASK_KEY] = task.id
    st.session_state[REASSIGN_RESULT_KEY] = result
    st.session_state[REASSIGN_DEVELOPER_KEY] = result.recommended


def _close_reassignment() -> None:
    for key in (
        REASSIGN_TASK_KEY,
        REASSIGN_DEVELOPER_KEY,
        REASSIGN_RESULT_KEY,
        REASSIGN_ERROR_KEY,
        REASSIGN_NOTICE_KEY,
        REVIEWER_TASK_KEY,
        REVIEWER_SELECT_KEY,
        REVIEWER_RESULT_KEY,
        REVIEWER_ERROR_KEY,
    ):
        st.session_state.pop(key, None)


def _confirm_reassignment(
    task: Task, reviews: Sequence[ReviewerRecommendation]
) -> None:
    st.session_state.pop(REASSIGN_ERROR_KEY, None)
    selected = st.session_state.get(REASSIGN_DEVELOPER_KEY)
    if not selected:
        st.session_state[REASSIGN_ERROR_KEY] = "Select a developer to re-assign to."
        return
    if selected == task.assigned_developer:
        st.session_state[REASSIGN_ERROR_KEY] = f"{selected} is already assigned."
        return
    try:
        backend.reassign_task(task.id, selected, task.assigned_developer or "")
    except DataStoreError as exc:
        st.session_state[REASSIGN_ERROR_KEY] = f"The task was not re-assigned. {exc}"
        return
    _close_reassignment()
    message = REASSIGNED_MESSAGE.format(
        title=task.title, old=task.assigned_developer, new=selected
    )
    if not backend.github_configured() and _open_reviews(reviews):
        message += LABELS_NOT_UPDATED_MESSAGE
    st.session_state[REASSIGN_NOTICE_KEY] = message


def _render_reassignment(task: Task, reviews: Sequence[ReviewerRecommendation]) -> None:
    result: AssignmentResult = st.session_state[REASSIGN_RESULT_KEY]
    st.markdown(f"**Task:** {_label(task)}")
    st.markdown(f"**Currently assigned to:** {task.assigned_developer}")
    if error := st.session_state.get(REASSIGN_ERROR_KEY):
        st.error(error)
    render_result(result, "developer")
    names = [score.name for score in result.scores]
    st.selectbox(
        "Re-assign to",
        options=names,
        index=None,
        placeholder="Select a developer",
        key=REASSIGN_DEVELOPER_KEY,
        format_func=lambda name: (
            f"{name} (current)" if name == task.assigned_developer else name
        ),
        disabled=not names,
    )
    confirm, cancel = button_row(2)
    confirm.button(
        "Confirm re-assignment",
        type="primary",
        key=f"confirm_{task.id}",
        on_click=_confirm_reassignment,
        args=(task, reviews),
        disabled=not names,
    )
    cancel.button("Cancel", key=f"cancel_{task.id}", on_click=_close_reassignment)


def _reviewer_key(task: Task, rec: ReviewerRecommendation) -> str:
    return f"{task.id}:{rec.pr_number}"


def _open_reviewer_reassignment(task: Task, rec: ReviewerRecommendation) -> None:
    _close_reassignment()
    # Ranked again now, so the default reflects today's workload.
    result = backend.recommend(
        task.title,
        task.specification,
        task.assigned_developer,
        role="reviewer",
    )
    st.session_state[REVIEWER_TASK_KEY] = _reviewer_key(task, rec)
    st.session_state[REVIEWER_RESULT_KEY] = result
    # Prefer the recommendation, unless it is the reviewer being replaced.
    st.session_state[REVIEWER_SELECT_KEY] = (
        result.recommended
        if result.recommended and result.recommended != rec.reviewer
        else next(
            (
                score.name
                for score in result.scores
                if score.name not in (rec.reviewer, task.assigned_developer)
            ),
            None,
        )
    )


def _confirm_reviewer_reassignment(task: Task, rec: ReviewerRecommendation) -> None:
    st.session_state.pop(REVIEWER_ERROR_KEY, None)
    selected = st.session_state.get(REVIEWER_SELECT_KEY)
    if not selected:
        error = "Select a developer to review the pull request."
    elif selected == rec.reviewer:
        error = f"{selected} is already the reviewer."
    elif selected == task.assigned_developer:
        error = f"{selected} is the task's developer and cannot review it."
    elif not backend.github_configured():
        error = GITHUB_NOT_CONFIGURED_MESSAGE
    else:
        try:
            backend.reassign_reviewer_on_github(
                task.id, rec.pr_number, selected, rec.reviewer or ""
            )
        except DataStoreError as exc:
            error = f"The reviewer was not changed. {exc}"
        else:
            _close_reassignment()
            st.session_state[REASSIGN_NOTICE_KEY] = REVIEWER_REASSIGNED_MESSAGE.format(
                number=rec.pr_number, old=rec.reviewer or "nobody", new=selected
            )
            return
    st.session_state[REVIEWER_ERROR_KEY] = error


def _render_reviewer_reassignment(task: Task, rec: ReviewerRecommendation) -> None:
    result: AssignmentResult = st.session_state[REVIEWER_RESULT_KEY]
    st.markdown(f"**Current reviewer:** {rec.reviewer or 'none'}")
    if error := st.session_state.get(REVIEWER_ERROR_KEY):
        st.error(error)
    render_result(result, "reviewer")
    # The task's own developer is never offered as a reviewer.
    names = [s.name for s in result.scores if s.name != task.assigned_developer]
    st.selectbox(
        "Re-assign reviewer to",
        options=names,
        index=None,
        placeholder="Select a developer",
        key=REVIEWER_SELECT_KEY,
        format_func=lambda name: f"{name} (current)" if name == rec.reviewer else name,
        disabled=not names,
    )
    key = _reviewer_key(task, rec)
    confirm, cancel = button_row(2)
    confirm.button(
        "Confirm reviewer",
        type="primary",
        key=f"confirm_reviewer_{key}",
        on_click=_confirm_reviewer_reassignment,
        args=(task, rec),
        disabled=not names,
    )
    cancel.button("Cancel", key=f"cancel_reviewer_{key}", on_click=_close_reassignment)


def _render_reviews(recommendations: Sequence[ReviewerRecommendation]) -> None:
    for rec in recommendations:
        pr = f"[#{rec.pr_number}]({rec.pr_url})" if rec.pr_url else f"#{rec.pr_number}"
        st.markdown(f"**Pull request {pr}** - recommended {_date(rec.created_at)}")
        if not rec.labelled:
            st.caption("The labels have not been added to GitHub yet.")
        # The scores explain the original recommendation, which stays as it was.
        render_recommendation(
            rec.recommended_reviewer, rec.notice, "reviewer", rec.reasoning
        )
        if rec.previous_reviewers:
            st.markdown(f"**Current reviewer:** {rec.reviewer or 'none'}")
            st.markdown("**Reviewer history**")
            for item in rec.previous_reviewers:
                _history_line(item.reviewer, item.assigned_at, item.unassigned_at)


def _open_reviews(
    reviews: Sequence[ReviewerRecommendation],
) -> list[ReviewerRecommendation]:
    """Recommendations whose pull request can still change reviewer."""
    return [rec for rec in reviews if rec.pr_state in (None, "open")]


def _render_actions(
    task: Task,
    reviews: Sequence[ReviewerRecommendation],
) -> None:
    """Show "Re-assign developer" and "Re-assign reviewer" side by side.

    A button is replaced by its own form while that form is open (only one form
    is open at a time), and the form is drawn below the row of buttons.
    """
    developer_open = st.session_state.get(REASSIGN_TASK_KEY) == task.id
    reviewer_open = st.session_state.get(REVIEWER_TASK_KEY)
    can_reassign = bool(task.assigned_developer) and not is_finished(
        task.pull_request_statuses
    )
    show_developer = can_reassign and not developer_open
    pending = [
        rec
        for rec in _open_reviews(reviews)
        if reviewer_open != _reviewer_key(task, rec)
    ]
    count = int(show_developer) + len(pending)
    github_ready = backend.github_configured()
    if count:
        columns = iter(button_row(count))
        if show_developer:
            next(columns).button(
                "Re-assign developer",
                key=f"reassign_{task.id}",
                on_click=_open_reassignment,
                args=(task, reviews),
            )
        for rec in pending:
            next(columns).button(
                "Re-assign reviewer",
                key=f"reassign_reviewer_{_reviewer_key(task, rec)}",
                on_click=_open_reviewer_reassignment,
                args=(task, rec),
                disabled=not github_ready,
                help=None if github_ready else GITHUB_NOT_CONFIGURED_MESSAGE,
            )
    if developer_open and can_reassign:
        _render_reassignment(task, reviews)
    for rec in _open_reviews(reviews):
        if reviewer_open == _reviewer_key(task, rec):
            _render_reviewer_reassignment(task, rec)


def _render_task(
    task: Task,
    reviews: Sequence[ReviewerRecommendation],
) -> None:
    assignee = task.assigned_developer or "unassigned"
    with st.expander(expander_title(task)):
        st.markdown(f"**Assigned to:** {assignee}")
        if task.recommended_developer:
            st.markdown(f"**Originally recommended:** {task.recommended_developer}")
        st.markdown("**Description**")
        st.text(task.description)
        st.markdown("**Technical specification**")
        st.markdown(task.specification)
        if task.previous_assignments:
            st.markdown("**Assignment history**")
            for item in task.previous_assignments:
                _history_line(item.developer, item.assigned_at, item.unassigned_at)
        if reviews:
            st.markdown("**Reviewer recommendation**")
            _render_reviews(reviews)
        _render_actions(task, reviews)


def render_task_overview() -> None:
    st.title("Tasks")
    try:
        tasks = backend.load_tasks()
    except DataStoreError as exc:
        st.error(str(exc))
        return
    try:
        recommendations = backend.load_recommendations()
    except DataStoreError:
        recommendations = []  # the tasks themselves are still worth showing
    # Shown once: consumed here so it is gone when the page is left and revisited.
    if notice := st.session_state.pop(REASSIGN_NOTICE_KEY, None):
        st.success(notice)
    if not tasks:
        st.info(NO_TASKS_MESSAGE)
        return
    query = st.text_input(
        "Search tasks",
        key=SEARCH_KEY,
        max_chars=MAX_QUERY_LENGTH,
        placeholder="Task number",
    )
    if problem := validate_query(query):
        st.error(problem)
        return
    tasks = search_tasks(tasks, query)
    if not tasks:
        st.info(NO_MATCH_MESSAGE)
        return
    for task in tasks:
        reviews = [r for r in recommendations if r.task_id == task.id]
        _render_task(task, reviews)
