"""Scenarios from features/githubsync/sync-now-button.feature."""

from unittest.mock import MagicMock

import httpx
import pytest
from fake_github import FakeGitHub, comment_json, pr_json

from flaskehals.domain.errors import DataStoreError
from flaskehals.integrations.github import GitHubConfig
from flaskehals.services.sync import sync_from_github

CONFIG = GitHubConfig(token="secret-token", repository="octo/repo")


def use(monkeypatch: pytest.MonkeyPatch, gh: FakeGitHub) -> None:
    monkeypatch.setattr(
        "flaskehals.services.sync.GitHubClient", lambda config: gh.client()
    )


def test_the_sync_reports_how_many_pull_requests_and_comments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    driver = MagicMock()
    use(
        monkeypatch, FakeGitHub([pr_json(1), pr_json(2)], {1: [comment_json(10, "hi")]})
    )
    result = sync_from_github(driver, CONFIG)
    assert (result.pull_requests, result.comments) == (2, 1)
    driver.session.assert_called_once()  # everything was written in one go


def test_a_github_failure_changes_nothing_and_hides_the_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    driver = MagicMock()
    gh = FakeGitHub([pr_json(1)])
    gh.override = lambda request: httpx.Response(500, json={"message": "boom"})
    use(monkeypatch, gh)
    with pytest.raises(DataStoreError, match="nothing was changed") as error:
        sync_from_github(driver, CONFIG)
    assert "secret-token" not in str(error.value)
    driver.session.assert_not_called()
