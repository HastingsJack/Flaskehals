"""Change the reviewer of any open pull request, in GitHub and in Neo4j.

See features/dashboard/reviewer-chat.feature.

Same order of steps as reviewer_reassignment.py, which shares
change_label_then_save, but for a pull request that need not belong to a task:
check in Neo4j, change the ``reviewer:`` label on GitHub, save in Neo4j, and undo
the label if saving fails. No history is stored. If the undo fails, the next sync
reads the label from GitHub back into the graph.
"""

from collections.abc import Callable

from neo4j import Driver
from neo4j.exceptions import DriverError, Neo4jError

from flaskehals.domain.errors import ReviewerReassignmentError
from flaskehals.domain.pr_planning import reviewer_label_changes
from flaskehals.domain.reviewer_rules import check_pull_request_reviewer_change
from flaskehals.integrations.github import GitHubClient, GitHubError
from flaskehals.integrations.github_labels import change_labels, undo_label_changes
from flaskehals.repositories.db import UNAVAILABLE_MESSAGE
from flaskehals.repositories.pull_request_store import (
    fetch_review_state,
    save_pull_request_reviewer,
)


def _validate(
    driver: Driver, number: int, new_reviewer: str, expected_current: str
) -> None:
    state = fetch_review_state(driver, number, new_reviewer)
    check_pull_request_reviewer_change(state, new_reviewer, expected_current)


def change_label_then_save(
    client: GitHubClient, number: int, new_reviewer: str, save: Callable[[], None]
) -> None:
    """Change the label on GitHub, then ``save``. Undo the label if saving fails."""
    try:
        pr = client.get_pull_request(number)
        if pr.state != "open":
            raise ReviewerReassignmentError("The pull request is not open any more.")
        add, remove = reviewer_label_changes(pr.labels, new_reviewer)
        change_labels(client, number, add, remove)
    except GitHubError as exc:
        raise ReviewerReassignmentError(f"GitHub failed: {exc}") from exc

    try:
        save()
    except (Neo4jError, DriverError) as exc:
        undo_label_changes(client, number, add, remove)
        raise ReviewerReassignmentError(UNAVAILABLE_MESSAGE) from exc
    except ReviewerReassignmentError:
        undo_label_changes(client, number, add, remove)
        raise


def change_reviewer(
    driver: Driver,
    client: GitHubClient,
    number: int,
    new_reviewer: str,
    expected_current: str,
) -> None:
    """Make ``new_reviewer`` the reviewer, or raise and leave the reviewer as it was."""
    try:
        _validate(driver, number, new_reviewer, expected_current)
    except (Neo4jError, DriverError) as exc:
        raise ReviewerReassignmentError(UNAVAILABLE_MESSAGE) from exc
    change_label_then_save(
        client,
        number,
        new_reviewer,
        lambda: save_pull_request_reviewer(
            driver, number, new_reviewer, expected_current
        ),
    )
