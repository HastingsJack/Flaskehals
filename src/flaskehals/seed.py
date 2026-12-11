"""Command line: load or remove the mock data (features/data/mock-data-seeding.feature).

Only nodes with ``seeded = true`` are ever replaced or removed. The seed owns the
developers' profiles, pull requests, comments, agent reviews, labels and the
mock repository, and links the already seeded tasks to seeded pull requests of
their assignee.
"""

import argparse
import logging
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from typing import LiteralString

from dotenv import load_dotenv
from neo4j import Driver, ManagedTransaction
from neo4j.exceptions import DriverError, Neo4jError

from flaskehals.domain.errors import DataStoreError
from flaskehals.repositories.db import load_neo4j_config, open_driver
from flaskehals.seed_data import (
    MOCK_REPOSITORY,
    SeedData,
    SeedPullRequest,
    build_seed_data,
)

logger = logging.getLogger(__name__)

_COUNT_REAL_PULL_REQUESTS: LiteralString = """
MATCH (p:PullRequest) WHERE p.seeded IS NULL RETURN count(p) AS total
"""

_REMOVE_SEEDED: tuple[LiteralString, ...] = (
    "MATCH (c:Comment {seeded: true}) DETACH DELETE c",
    "MATCH (r:AgentReview {seeded: true}) DETACH DELETE r",
    "MATCH (p:PullRequest {seeded: true}) DETACH DELETE p",
    # A label also used by a real pull request is real data and stays.
    """MATCH (l:Label {seeded: true})
       WHERE NOT EXISTS { (l)<-[:HAS_LABEL]-(p:PullRequest) WHERE p.seeded IS NULL }
       DETACH DELETE l""",
    "MATCH (r:Repository {seeded: true}) DETACH DELETE r",
    "MATCH (d:Developer {seeded: true}) WHERE NOT (d)--() DELETE d",
)

# The sync only sets the picture when it creates a developer, so the role and
# level written here survive a sync.
_WRITE_DEVELOPERS: LiteralString = """
UNWIND $developers AS row
MERGE (d:Developer {name: row.name})
    ON CREATE SET d.seeded = true
SET d.picture = row.picture,
    d.role = row.role,
    d.experience_level = row.experience_level
"""

_WRITE_PULL_REQUESTS: LiteralString = """
MERGE (repo:Repository {full_name: $repository})
    ON CREATE SET repo.seeded = true
WITH repo
UNWIND $pull_requests AS row
CREATE (p:PullRequest {
    github_id: row.github_id, number: row.number, title: row.title,
    url: row.url, state: row.state, draft: row.draft, priority: row.priority,
    created_at: datetime(row.created_at), updated_at: datetime(row.updated_at),
    closed_at: datetime(row.closed_at), merged_at: datetime(row.merged_at),
    additions: row.additions, deletions: row.deletions,
    changed_files: row.changed_files, seeded: true})
CREATE (p)-[:IN_REPOSITORY]->(repo)
WITH p, row
MATCH (author:Developer {name: row.author})
CREATE (author)-[:AUTHORED]->(p)
WITH p, row
MATCH (reviewer:Developer {name: row.reviewer})
CREATE (reviewer)-[:ASSIGNED_TO_REVIEW]->(p)
WITH p, row
UNWIND row.labels AS label
MERGE (l:Label {name: label})
    ON CREATE SET l.seeded = true
CREATE (p)-[:HAS_LABEL]->(l)
"""

_WRITE_COMMENTS: LiteralString = """
UNWIND $comments AS row
MATCH (p:PullRequest {github_id: row.pull_request_id})
MATCH (d:Developer {name: row.author})
CREATE (c:Comment {
    github_id: row.github_id, author: row.author, body: row.body,
    created_at: datetime(row.created_at), updated_at: datetime(row.created_at),
    outcome: row.outcome, seeded: true})
CREATE (c)-[:ON]->(p)
CREATE (d)-[:WROTE]->(c)
"""

_WRITE_AGENT_REVIEWS: LiteralString = """
UNWIND $reviews AS row
MATCH (p:PullRequest {github_id: row.pull_request_id})
CREATE (p)-[:HAS_AGENT_REVIEW]->(:AgentReview {
    agent: row.agent, verdict: row.verdict, reason: row.reason, seeded: true})
"""

_SEEDED_TASKS: LiteralString = """
MATCH (d:Developer)-[:ASSIGNED_TO]->(t:Task {seeded: true})
RETURN t.id AS task_id, d.name AS developer ORDER BY t.number
"""

_LINK_TASKS: LiteralString = """
UNWIND $links AS row
MATCH (t:Task {id: row.task_id})
MATCH (p:PullRequest {github_id: row.pull_request_id})
MERGE (t)-[:HAS_PULL_REQUEST]->(p)
"""


def link_tasks(
    tasks: list[tuple[str, str]], pull_requests: tuple[SeedPullRequest, ...]
) -> list[tuple[str, int]]:
    """Link each (task id, assignee) to a PR of the assignee; every third gets two.

    The pull requests of one developer cycle through open, merged and closed,
    so consecutive ones give the tasks a mix of statuses.
    """
    links: list[tuple[str, int]] = []
    taken: dict[str, int] = {}
    for task_id, developer in tasks:
        own = [pr for pr in pull_requests if pr.author == developer]
        if not own:
            continue
        position = taken.get(developer, 0)
        count = 2 if position % 3 == 0 else 1
        for step in range(count):
            links.append((task_id, own[(position * 2 + step) % len(own)].github_id))
        taken[developer] = position + 1
    return links


def _pull_request_rows(data: SeedData) -> list[dict[str, object]]:
    return [
        {
            "github_id": pr.github_id,
            "number": pr.number,
            "title": pr.title,
            "url": pr.url,
            "state": pr.state,
            "draft": pr.draft,
            "priority": pr.priority,
            "created_at": pr.created_at.isoformat(),
            "updated_at": (pr.closed_at or pr.created_at).isoformat(),
            "closed_at": pr.closed_at.isoformat() if pr.closed_at else None,
            "merged_at": pr.merged_at.isoformat() if pr.merged_at else None,
            "additions": pr.additions,
            "deletions": pr.deletions,
            "changed_files": pr.changed_files,
            "author": pr.author,
            "reviewer": pr.reviewer,
            "labels": list(pr.labels),
        }
        for pr in data.pull_requests
    ]


def _comment_rows(data: SeedData) -> list[dict[str, object]]:
    return [
        {
            "pull_request_id": pr.github_id,
            "github_id": comment.github_id,
            "author": comment.author,
            "body": comment.body,
            "created_at": comment.created_at.isoformat(),
            "outcome": comment.outcome,
        }
        for pr in data.pull_requests
        for comment in pr.comments
    ]


def _agent_review_rows(data: SeedData) -> list[dict[str, object]]:
    return [
        {"pull_request_id": pr.github_id, **asdict(verdict)}
        for pr in data.pull_requests
        for verdict in pr.agent_verdicts
    ]


def _replace_seed(tx: ManagedTransaction, data: SeedData) -> None:
    for query in _REMOVE_SEEDED:
        tx.run(query)
    tx.run(
        _WRITE_DEVELOPERS,
        developers=[
            {
                "name": d.name,
                "picture": d.picture,
                "role": d.role,
                "experience_level": d.experience_level,
            }
            for d in data.developers
        ],
    )
    tx.run(
        _WRITE_PULL_REQUESTS,
        repository=MOCK_REPOSITORY,
        pull_requests=_pull_request_rows(data),
    )
    tx.run(_WRITE_COMMENTS, comments=_comment_rows(data))
    tx.run(_WRITE_AGENT_REVIEWS, reviews=_agent_review_rows(data))
    tasks = [(r["task_id"], r["developer"]) for r in tx.run(_SEEDED_TASKS)]
    tx.run(
        _LINK_TASKS,
        links=[
            {"task_id": task_id, "pull_request_id": pr_id}
            for task_id, pr_id in link_tasks(tasks, data.pull_requests)
        ],
    )


def seed(driver: Driver, data: SeedData) -> None:
    """Replace the seeded data in one transaction, so a failure changes nothing."""
    with driver.session() as session:
        session.execute_write(_replace_seed, data)


def remove_seed(driver: Driver) -> None:
    def work(tx: ManagedTransaction) -> None:
        for query in _REMOVE_SEEDED:
            tx.run(query)

    with driver.session() as session:
        session.execute_write(work)


def has_real_pull_requests(driver: Driver) -> bool:
    records, _, _ = driver.execute_query(_COUNT_REAL_PULL_REQUESTS)
    return records[0]["total"] > 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_dotenv()
    parser = argparse.ArgumentParser(description="Load or remove the mock data.")
    parser.add_argument("--clean", action="store_true", help="remove seeded data")
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="allow seeding a database that already contains synced pull requests",
    )
    args = parser.parse_args()

    config = load_neo4j_config()
    if config is None:
        logger.error(
            "Seed is not configured. Set NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD."
        )
        return 1

    try:
        data = build_seed_data(datetime.now(UTC))
        with open_driver(config) as driver:
            if args.clean:
                remove_seed(driver)
                logger.info("Removed the seeded data.")
                return 0
            if has_real_pull_requests(driver) and not args.confirm:
                logger.error(
                    "The database contains synced pull requests. "
                    "Run again with --confirm to add the mock data next to them."
                )
                return 1
            seed(driver, data)
    except (ValueError, DataStoreError) as exc:
        logger.error("Seed failed: %s", exc)
        return 1
    except (Neo4jError, DriverError) as exc:
        logger.error("Seed failed while writing to Neo4j: %s", exc)
        return 1

    logger.info(
        "Seeded %d developers and %d pull requests.",
        len(data.developers),
        len(data.pull_requests),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
