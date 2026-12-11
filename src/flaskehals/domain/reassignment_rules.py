"""When a task may be re-assigned (features/tasks/task-reassignment-finished-tasks.feature)."""

from collections.abc import Mapping
from typing import Any

from flaskehals.domain.errors import DataStoreError
from flaskehals.domain.pr_status import classify_rows, is_finished

FINISHED_TASK_MESSAGE = "Finished tasks (merged or closed) cannot be re-assigned."


def check_reassignment(
    state: Mapping[str, Any] | None,
    new_developer: str,
    expected_current: str | None,
) -> None:
    """Raise DataStoreError unless the task may move to ``new_developer``.

    ``expected_current`` is the assignee the caller saw.
    """
    if state is None:
        raise DataStoreError("The task no longer exists.")
    if state["current"] is None:
        raise DataStoreError("The task has no current assignee to replace.")
    if is_finished(classify_rows(state.get("pull_requests", []))):
        raise DataStoreError(FINISHED_TASK_MESSAGE)
    if state["current"] != expected_current:
        raise DataStoreError(
            f"The task is now assigned to {state['current']}. Reload and try again."
        )
    if state["current"] == new_developer:
        raise DataStoreError(f"{new_developer} is already assigned to this task.")
    if state["target"] is None:
        raise DataStoreError(f"Developer '{new_developer}' no longer exists in Neo4j.")
