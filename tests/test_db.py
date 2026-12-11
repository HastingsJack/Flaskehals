"""Opening the Neo4j driver: one place for connection errors and constraints."""

from unittest.mock import MagicMock

import pytest
from neo4j.exceptions import ServiceUnavailable

from flaskehals.domain.errors import DataStoreError
from flaskehals.repositories import db
from flaskehals.repositories.db import Neo4jConfig, open_driver

CONFIG = Neo4jConfig("neo4j://localhost:7687", "neo4j", "secret")
ENV = {"NEO4J_URI": "neo4j://x", "NEO4J_USERNAME": "u", "NEO4J_PASSWORD": "p"}


@pytest.mark.parametrize("missing", list(ENV))
def test_config_is_none_when_a_value_is_missing(missing: str) -> None:
    env = {k: v for k, v in ENV.items() if k != missing}
    assert db.load_neo4j_config(env) is None


def test_config_is_loaded_from_the_environment() -> None:
    assert db.load_neo4j_config(ENV) == Neo4jConfig("neo4j://x", "u", "p")


def test_open_driver_turns_neo4j_failure_into_a_safe_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    driver = MagicMock()
    driver.verify_connectivity.side_effect = ServiceUnavailable("secret details")
    monkeypatch.setattr(db.GraphDatabase, "driver", lambda *a, **k: driver)
    with pytest.raises(DataStoreError) as error:
        open_driver(CONFIG)
    assert "secret details" not in str(error.value)
    driver.close.assert_called_once()
