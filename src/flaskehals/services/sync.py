"""Synchronise GitHub pull requests into Neo4j.

Run with: uv run flaskehals-sync

All GitHub data is fetched before anything is written, and the Neo4j write
is a single transaction. If GitHub fails partway through, existing Neo4j
data is left untouched.
"""

import logging
import sys
from dataclasses import dataclass

from neo4j import Driver

from flaskehals.domain.errors import DataStoreError
from flaskehals.domain.interpretation import interpret_comment, interpret_labels
from flaskehals.integrations.github import (
    GitHubClient,
    GitHubConfig,
    GitHubError,
)
from flaskehals.repositories.pull_request_store import (
    SyncedComment,
    SyncedPullRequest,
    write_pull_requests,
)
from flaskehals.services.cli import run_script

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SyncResult:
    pull_requests: int
    comments: int


def fetch_pull_requests(client: GitHubClient) -> list[SyncedPullRequest]:
    """Fetch all pull requests and comments and interpret labels/comments."""
    result: list[SyncedPullRequest] = []
    for number in client.list_pull_request_numbers():
        pr = client.get_pull_request(number)
        labels = interpret_labels(pr.labels)
        comments = tuple(
            SyncedComment(comment, interpret_comment(comment.body, labels.reviewer))
            for comment in client.list_comments(number)
        )
        result.append(SyncedPullRequest(pr, labels, comments))
    return result


def sync(client: GitHubClient, driver: Driver) -> SyncResult:
    pull_requests = fetch_pull_requests(client)
    write_pull_requests(driver, client.repository, pull_requests)
    return SyncResult(
        pull_requests=len(pull_requests),
        comments=sum(len(pr.comments) for pr in pull_requests),
    )


def sync_from_github(driver: Driver, config: GitHubConfig) -> SyncResult:
    """Run a sync for the app. GitHub failures become a message that is safe to show."""
    try:
        with GitHubClient(config) as client:
            return sync(client, driver)
    except GitHubError as exc:
        raise DataStoreError(f"GitHub sync failed, nothing was changed: {exc}") from exc


def main() -> int:
    result = run_script(sync)
    if result is None:
        return 1
    logger.info(
        "Synchronised %d pull requests and %d comments",
        result.pull_requests,
        result.comments,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
