"""Change the reviewer of any open pull request, in GitHub and in Neo4j.

No Streamlit code here. See features/dashboard/reviewer-chat.feature.

Same order of steps as reviewer_reassignment.py, which shares
change_label_then_save, but for a pull request that need not belong to a task:
check in Neo4j, change the ``reviewer:`` label on GitHub, save in Neo4j, and undo
the label if saving fails. No history is stored. If the undo fails, the next sync
reads the label from GitHub back into the graph.
"""

from collections.abc import Callable
from typing import Any, LiteralString

from neo4j import Driver, ManagedTransaction
from neo4j.exceptions import DriverError, Neo4jError

from flaskehals.db import UNAVAILABLE_MESSAGE
from flaskehals.github import GitHubClient, GitHubError
from flaskehals.github_labels import change_labels, undo_label_changes
from flaskehals.pr_planning import reviewer_label_changes
from flaskehals.reviewer_recommendations import ReviewerReassignmentError

_STATE: LiteralString = """
MATCH (p:PullRequest {number: $number})
OPTIONAL MATCH (author:Developer)-[:AUTHORED]->(p)
OPTIONAL MATCH (current:Developer)-[:ASSIGNED_TO_REVIEW]->(p)
OPTIONAL MATCH (target:Developer {name: $new_reviewer})
RETURN p.state AS state,
       coalesce(p.seeded, false) AS seeded,
       author.name AS author,
       current.name AS current,
       target.name AS target
LIMIT 1
"""

# Moves the ASSIGNED_TO_REVIEW edge (what the sync derives from the reviewer:
# label), so workload is right before the next sync runs.
_CHANGE: LiteralString = """
MATCH (p:PullRequest {number: $number})
MATCH (target:Developer {name: $new_reviewer})
OPTIONAL MATCH (:Developer)-[old:ASSIGNED_TO_REVIEW]->(p)
DELETE old
WITH DISTINCT p, target
MERGE (target)-[:ASSIGNED_TO_REVIEW]->(p)
"""


def check_change(state: Any, new_reviewer: str, expected_current: str) -> None:
    """Raise ReviewerReassignmentError unless ``new_reviewer`` may take over.

    ``state`` is the row from _STATE (None if the pull request is gone);
    ``expected_current`` is the reviewer the caller saw ("" for none).
    """
    if state is None:
        raise ReviewerReassignmentError("The pull request no longer exists.")
    if state["seeded"]:
        raise ReviewerReassignmentError(
            "This is demo data that does not exist on GitHub, so it cannot be changed."
        )
    if state["state"] != "open":
        raise ReviewerReassignmentError("The pull request is not open any more.")
    current = state["current"] or ""
    if current != expected_current:
        raise ReviewerReassignmentError(
            f"The reviewer is now {current or 'unassigned'}. Reload and try again."
        )
    if new_reviewer == current:
        raise ReviewerReassignmentError(f"{new_reviewer} is already the reviewer.")
    if new_reviewer == state["author"]:
        raise ReviewerReassignmentError(
            f"{new_reviewer} wrote the pull request and cannot review it."
        )
    if state["target"] is None:
        raise ReviewerReassignmentError(
            f"Developer '{new_reviewer}' does not exist in Neo4j."
        )


def _validate(
    driver: Driver, number: int, new_reviewer: str, expected_current: str
) -> None:
    records, _, _ = driver.execute_query(
        _STATE, number=number, new_reviewer=new_reviewer
    )
    check_change(records[0] if records else None, new_reviewer, expected_current)


def _save(
    driver: Driver, number: int, new_reviewer: str, expected_current: str
) -> None:
    def work(tx: ManagedTransaction) -> None:
        state = tx.run(_STATE, number=number, new_reviewer=new_reviewer).single()
        check_change(state, new_reviewer, expected_current)
        tx.run(_CHANGE, number=number, new_reviewer=new_reviewer)

    with driver.session() as session:
        session.execute_write(work)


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
        lambda: _save(driver, number, new_reviewer, expected_current),
    )
