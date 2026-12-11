"""When a reviewer may be changed: on a task's pull request, or on any pull request."""

from typing import Any

from flaskehals.domain.errors import ReviewerReassignmentError


def check_task_reviewer_change(
    state: Any, new_reviewer: str, expected_current: str
) -> None:
    """Raise ReviewerReassignmentError unless ``new_reviewer`` may take over.

    ``state`` is the row of the task's recommendation (None if it is gone).
    """
    if state is None:
        raise ReviewerReassignmentError(
            "The task or its pull request no longer exists."
        )
    _check_common(
        state,
        new_reviewer,
        expected_current,
        owner=state["developer"],
        owner_message="is the task's developer and cannot review their own pull request.",
    )


def check_pull_request_reviewer_change(
    state: Any, new_reviewer: str, expected_current: str
) -> None:
    """Raise ReviewerReassignmentError unless ``new_reviewer`` may take over.

    ``state`` is the row read for the pull request (None if it is gone).
    """
    if state is None:
        raise ReviewerReassignmentError("The pull request no longer exists.")
    if state["seeded"]:
        raise ReviewerReassignmentError(
            "This is demo data that does not exist on GitHub, so it cannot be changed."
        )
    if state["state"] != "open":
        raise ReviewerReassignmentError("The pull request is not open any more.")
    _check_common(
        state,
        new_reviewer,
        expected_current,
        owner=state["author"],
        owner_message="wrote the pull request and cannot review it.",
    )


def _check_common(
    state: Any,
    new_reviewer: str,
    expected_current: str,
    owner: str | None,
    owner_message: str,
) -> None:
    """``expected_current`` is the reviewer the caller saw ("" for none), so a
    change made by someone else in the meantime is never overwritten."""
    current = state["current"] or ""
    if current != expected_current:
        raise ReviewerReassignmentError(
            f"The reviewer is now {current or 'unassigned'}. Reload and try again."
        )
    if new_reviewer == current:
        raise ReviewerReassignmentError(f"{new_reviewer} is already the reviewer.")
    if new_reviewer == owner:
        raise ReviewerReassignmentError(f"{new_reviewer} {owner_message}")
    if state["target"] is None:
        raise ReviewerReassignmentError(
            f"Developer '{new_reviewer}' does not exist in Neo4j."
        )
