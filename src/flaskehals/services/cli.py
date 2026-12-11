"""Shared start-up for the command line scripts (sync and labelling)."""

import logging
from collections.abc import Callable

from dotenv import load_dotenv
from neo4j import Driver
from neo4j.exceptions import DriverError, Neo4jError

from flaskehals.domain.errors import DataStoreError
from flaskehals.integrations.github import GitHubClient, GitHubError, load_github_config
from flaskehals.repositories.db import load_neo4j_config, open_driver

logger = logging.getLogger(__name__)

NOT_CONFIGURED_MESSAGE = (
    "GitHub or Neo4j is not configured. Set GITHUB_TOKEN (labelling needs write "
    "access to Issues), GITHUB_REPOSITORY (owner/name), NEO4J_URI, NEO4J_USERNAME "
    "and NEO4J_PASSWORD."
)


def run_script[T](work: Callable[[GitHubClient, Driver], T]) -> T | None:
    """Load .env, connect to GitHub and Neo4j, and run ``work(client, driver)``.

    Returns None, after logging why, when the configuration is missing or
    GitHub or Neo4j fails. Both scripts read everything before they write, and
    write in one transaction, so a failure here means nothing was changed.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_dotenv()
    github_config = load_github_config()
    neo4j_config = load_neo4j_config()
    if github_config is None or neo4j_config is None:
        logger.error(NOT_CONFIGURED_MESSAGE)
        return None
    try:
        with GitHubClient(github_config) as client, open_driver(neo4j_config) as driver:
            return work(client, driver)
    except GitHubError as exc:
        logger.error("GitHub failed, nothing was changed: %s", exc)
    except DataStoreError as exc:
        logger.error("%s Nothing was changed.", exc)
    except (Neo4jError, DriverError) as exc:
        logger.error("Neo4j failed, nothing was changed: %s", exc)
    return None
