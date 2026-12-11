from datetime import datetime, timedelta
from unittest.mock import MagicMock

import bcrypt
import pytest

from flaskehals.domain.review_stages import (
    StageHistory,
    StagePullRequest,
    review_event,
    stage_history,
)
from flaskehals.domain.time_window import WINDOW_DAYS
from flaskehals.seed_data import build_seed_data

TEST_USERNAME = "reviewer"
TEST_PASSWORD = "correct horse battery staple"
# Low cost factor keeps the tests fast; production hashes should use the default.
TEST_PASSWORD_HASH = bcrypt.hashpw(
    TEST_PASSWORD.encode(), bcrypt.gensalt(rounds=4)
).decode()


@pytest.fixture
def auth_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_USERNAME", TEST_USERNAME)
    monkeypatch.setenv("AUTH_PASSWORD_HASH", TEST_PASSWORD_HASH)


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop a developer's real .env from leaking into tests.

    app.py re-imports load_dotenv on every AppTest run, so patching the dotenv
    module covers it. cli.py imported it once at import time, so it needs
    its own patch.
    """

    def noop(*args: object, **kwargs: object) -> bool:
        return False

    monkeypatch.setattr("dotenv.load_dotenv", noop)
    monkeypatch.setattr("flaskehals.services.cli.load_dotenv", noop)


@pytest.fixture
def neo4j_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neo4j settings, and a driver that never really connects."""
    monkeypatch.setenv("NEO4J_URI", "neo4j://localhost:7687")
    monkeypatch.setenv("NEO4J_USERNAME", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "secret")
    monkeypatch.setattr(
        "flaskehals.repositories.db.open_driver", lambda config: MagicMock()
    )


@pytest.fixture(autouse=True)
def empty_status_overview(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dashboard tests that ignore the charts get an empty overview."""
    from flaskehals.domain.status_overview import StatusOverview, count_statuses

    monkeypatch.setattr(
        "flaskehals.repositories.status_overview.fetch_status_overview",
        lambda driver, days, developer: StatusOverview(
            count_statuses([]), {}, count_statuses([]), {}
        ),
    )


@pytest.fixture(autouse=True)
def nothing_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dashboard tests that ignore the bottlenecks see no waiting pull requests."""
    monkeypatch.setattr(
        "flaskehals.repositories.bottlenecks.fetch_waiting_pull_requests",
        lambda driver: [],
    )
    monkeypatch.setattr(
        "flaskehals.repositories.tasks.fetch_developer_profiles", lambda driver: []
    )
    monkeypatch.setattr(
        "flaskehals.repositories.review_stages.fetch_stage_pull_requests",
        lambda driver, days: [],
    )


def seed_histories(now: datetime) -> list[StageHistory]:
    """The seeded pull requests the stage query returns: open ones that are not
    drafts, and those merged in the time window."""
    window_start = now - timedelta(days=WINDOW_DAYS)
    histories = []
    for pr in build_seed_data(now).pull_requests:
        is_open = pr.state == "open" and not pr.draft
        if not is_open and (pr.merged_at is None or pr.merged_at < window_start):
            continue
        events = (
            review_event(_hours(pr.created_at, c.created_at), c.outcome, c.body)
            for c in pr.comments
        )
        histories.append(
            stage_history(
                StagePullRequest(
                    pr.number,
                    pr.title,
                    pr.author,
                    pr.reviewer,
                    pr.merged_at is not None,
                    pr.additions + pr.deletions,
                    _hours(pr.created_at, pr.merged_at or now),
                    _hours(pr.created_at, now),
                    tuple(e for e in events if e is not None),
                )
            )
        )
    return histories


def _hours(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / 3600
