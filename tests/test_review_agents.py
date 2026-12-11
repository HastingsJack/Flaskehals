"""Scenarios from features/dashboard/ai-review-agents.feature."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from conftest import TEST_PASSWORD, TEST_USERNAME
from streamlit.testing.v1 import AppTest

from flaskehals.domain.bottlenecks import WaitingPullRequest
from flaskehals.domain.errors import DataStoreError, OpenRouterError
from flaskehals.domain.review_agents import (
    AGENTS,
    APPROVE,
    CHANGES,
    FAST_TRACK,
    HUMAN_REVIEW,
    LIGHT_REVIEW,
    SECURITY,
    UNAVAILABLE,
    AgentVerdict,
    format_agreement,
    review_level,
)
from flaskehals.integrations.github import GitHubError
from flaskehals.integrations.openrouter import (
    OpenRouterConfig,
    load_review_agent_configs,
)
from flaskehals.repositories.bottlenecks import fetch_waiting_pull_requests
from flaskehals.seed_data import build_seed_data
from flaskehals.services import agent_review, backend

APP_PATH = str(Path(__file__).parents[1] / "src" / "flaskehals" / "frontend" / "app.py")
APPROVE_ANSWER = '{"verdict": "approve", "reason": "Looks fine."}'


def verdicts(*asking_for_changes: str, unavailable: str = "") -> list[AgentVerdict]:
    result = []
    for agent in AGENTS:
        if agent.name == unavailable:
            result.append(AgentVerdict(agent.name, UNAVAILABLE, "failed"))
        elif agent.name in asking_for_changes:
            result.append(AgentVerdict(agent.name, CHANGES, "problem"))
        else:
            result.append(AgentVerdict(agent.name, APPROVE, "fine"))
    return result


# Agreement and review level


def test_the_agreement_shows_approvals_out_of_five() -> None:
    assert format_agreement(verdicts("Testing")) == "4/5 (80%)"


@pytest.mark.parametrize(
    ("reviews", "priority", "level"),
    [
        (verdicts(), "low", FAST_TRACK),
        (verdicts(), "critical", LIGHT_REVIEW),
        (verdicts("Testing"), "low", LIGHT_REVIEW),
        (verdicts(SECURITY), "low", HUMAN_REVIEW),
        (verdicts("Testing", "Simplicity"), "low", HUMAN_REVIEW),
        (verdicts(unavailable="Testing"), "low", LIGHT_REVIEW),
        (verdicts(unavailable=SECURITY), "low", HUMAN_REVIEW),
    ],
    ids=[
        "every agent approves",
        "critical is never fast-tracked",
        "four approve",
        "security blocks",
        "three approve",
        "unavailable agent prevents fast-track",
        "unavailable security agent blocks",
    ],
)
def test_review_level(reviews: list[AgentVerdict], priority: str, level: str) -> None:
    assert review_level(reviews, priority) == level


# Running the agents


def test_each_agent_gets_its_own_request_with_only_its_own_focus() -> None:
    client = MagicMock()
    client.get_pull_request_diff.return_value = "+ added line"
    requests: list[list[dict[str, str]]] = []
    progress: list[str] = []

    def complete(messages: list[dict[str, str]]) -> str:
        requests.append(messages)
        return APPROVE_ANSWER

    driver = MagicMock()
    result = agent_review.review_pull_request(
        driver,
        client,
        7,
        "Add login",
        [complete] * len(AGENTS),
        lambda a: progress.append(a.name),
    )

    assert progress == [agent.name for agent in AGENTS]
    assert len(requests) == len(AGENTS)
    for agent, messages in zip(AGENTS, requests, strict=True):
        system = messages[0]["content"]
        assert agent.focus in system
        assert not any(other.focus in system for other in AGENTS if other != agent)
        assert "Add login" in messages[1]["content"]
        assert "+ added line" in messages[1]["content"]
    assert [v.verdict for v in result] == [APPROVE] * len(AGENTS)
    driver.execute_query.assert_called_once()


def test_a_long_diff_is_clipped() -> None:
    messages = agent_review.build_messages(AGENTS[0], "T", "x" * 50_000)
    assert len(messages[1]["content"]) < agent_review.MAX_DIFF_CHARS + 200
    assert "[diff clipped]" in messages[1]["content"]


@pytest.mark.parametrize(
    "answer",
    [
        "Looks good to me!",
        '{"verdict": "maybe", "reason": "Not sure."}',
        '{"verdict": "approve"}',
        '["approve"]',
    ],
    ids=["not json", "unknown verdict", "no reason", "not an object"],
)
def test_a_rejected_answer_makes_the_agent_unavailable(answer: str) -> None:
    verdict = agent_review.ask_agent(AGENTS[2], "T", "diff", lambda m: answer)
    assert (verdict.agent, verdict.verdict) == ("Testing", UNAVAILABLE)


def test_an_agent_that_fails_on_every_model_is_unavailable_and_others_still_run() -> (
    None
):
    answers = iter([OpenRouterError("rate limited"), *[APPROVE_ANSWER] * 4])

    def complete(messages: list[dict[str, str]]) -> str:
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client = MagicMock()
    client.get_pull_request_diff.return_value = "diff"
    result = agent_review.review_pull_request(
        MagicMock(), client, 1, "T", [complete] * len(AGENTS), lambda a: None
    )
    assert [v.verdict for v in result] == [UNAVAILABLE] + [APPROVE] * 4


def test_an_answer_in_a_code_fence_is_accepted() -> None:
    fenced = f"```json\n{APPROVE_ANSWER}\n```"
    verdict = agent_review.ask_agent(AGENTS[0], "T", "diff", lambda m: fenced)
    assert verdict == AgentVerdict(SECURITY, APPROVE, "Looks fine.")


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch, neo4j_env: None) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "key")
    monkeypatch.setenv("GITHUB_TOKEN", "token")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")


@pytest.mark.usefixtures("configured")
def test_github_failure_stops_before_any_agent_and_keeps_earlier_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(self: object, number: int) -> str:
        raise GitHubError("GitHub returned 500 for https://api.github.com/secret")

    monkeypatch.setattr(
        "flaskehals.integrations.github.GitHubClient.get_pull_request_diff", fail
    )
    asked = MagicMock()
    stored = MagicMock()
    monkeypatch.setattr("flaskehals.integrations.openrouter.request_completion", asked)
    monkeypatch.setattr(
        "flaskehals.repositories.agent_reviews.replace_agent_reviews", stored
    )

    with pytest.raises(DataStoreError) as error:
        backend.run_review_agents(1, "T", lambda agent: None)

    assert "api.github.com" not in str(error.value)
    asked.assert_not_called()
    stored.assert_not_called()


def test_missing_settings_are_named(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("OPENROUTER_API_KEY", "GITHUB_TOKEN", "GITHUB_REPOSITORY"):
        monkeypatch.delenv(name, raising=False)
    assert backend.review_agent_missing_settings() == [
        "OPENROUTER_API_KEY",
        "GITHUB_TOKEN",
        "GITHUB_REPOSITORY",
    ]


# Configuration


@pytest.mark.usefixtures("configured")
def test_every_agent_asks_a_different_free_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "flaskehals.integrations.github.GitHubClient.get_pull_request_diff",
        lambda self, number: "diff",
    )
    models: list[str] = []

    def ask(config: OpenRouterConfig, messages: object, purpose: str) -> str:
        models.append(config.model)
        return APPROVE_ANSWER

    monkeypatch.setattr("flaskehals.integrations.openrouter.request_completion", ask)
    monkeypatch.setattr(
        "flaskehals.repositories.agent_reviews.replace_agent_reviews", MagicMock()
    )
    backend.run_review_agents(1, "T", lambda agent: None)
    assert len(set(models)) == len(AGENTS)
    assert all(model.endswith(":free") for model in models)


def test_fewer_models_than_agents_are_reused_and_keep_the_backups() -> None:
    configs = load_review_agent_configs(
        len(AGENTS),
        {
            "OPENROUTER_API_KEY": "key",
            "OPENROUTER_REVIEW_AGENT_MODELS": "a, b",
            "OPENROUTER_FALLBACK_MODELS": "b1,b2",
        },
    )
    assert configs is not None
    assert [c.model for c in configs] == ["a", "b", "a", "b", "a"]
    assert all(c.fallback_models == ("b1", "b2") for c in configs)


def test_agents_have_no_models_without_an_api_key() -> None:
    assert load_review_agent_configs(len(AGENTS), {}) is None


# Stored results


def test_stored_results_are_loaded_with_the_waiting_pull_requests() -> None:
    driver = MagicMock()
    driver.execute_query.return_value = (
        [
            {"number": 1, "title": "A", "author": "Hans", "reviewer": "Peter",
             "waiting_hours": 5, "seeded": False, "priority": "low",
             "agent_reviews": [
                 {"agent": SECURITY, "verdict": CHANGES, "reason": "Token."}
             ]},
        ],
        None,
        None,
    )  # fmt: skip
    (pr,) = fetch_waiting_pull_requests(driver)
    assert pr.priority == "low"
    assert pr.agent_verdicts == (AgentVerdict(SECURITY, CHANGES, "Token."),)


# Seeded data


def test_every_waiting_seeded_pull_request_has_a_result_from_each_agent() -> None:
    data = build_seed_data(datetime(2026, 12, 1, tzinfo=UTC))
    waiting = [pr for pr in data.pull_requests if pr.is_waiting]
    assert waiting
    for pr in waiting:
        assert [v.agent for v in pr.agent_verdicts] == [a.name for a in AGENTS]
    assert not any(pr.agent_verdicts for pr in data.pull_requests if not pr.is_waiting)

    levels = {review_level(pr.agent_verdicts, pr.priority) for pr in waiting}
    assert levels == {FAST_TRACK, LIGHT_REVIEW, HUMAN_REVIEW}
    assert any(
        v.agent == SECURITY and v.verdict == CHANGES
        for pr in waiting
        for v in pr.agent_verdicts
    )


# The Review Desk


SEEDED = WaitingPullRequest(
    9011, "Seeded PR", "Hans", "Niels", 30, seeded=True, priority="low",
    agent_verdicts=tuple(verdicts("Testing")),
)  # fmt: skip
REAL = WaitingPullRequest(42, "Real PR", "Ole", "Hans", 5, priority="low")


@pytest.fixture
def review_desk(monkeypatch: pytest.MonkeyPatch, auth_env: None) -> AppTest:
    monkeypatch.setattr(
        "flaskehals.repositories.developers.fetch_developer_overview", lambda *a: []
    )
    monkeypatch.setattr(
        "flaskehals.repositories.bottlenecks.fetch_waiting_pull_requests",
        lambda driver: [SEEDED, REAL],
    )
    return AppTest.from_file(APP_PATH)


def open_review_desk(at: AppTest) -> AppTest:
    at.run()
    at.text_input(key="login_username").input(TEST_USERNAME)
    at.text_input(key="login_password").input(TEST_PASSWORD)
    at.button[0].click().run()
    at._page_hash = next(
        h
        for h, info in at._registered_pages.items()
        if info.get("url_pathname") == "review-desk"
    )
    return at.run()


def run_agents_button(at: AppTest):  # type: ignore[no-untyped-def]
    (button,) = [b for b in at.button if b.label == "Run agents"]
    return button


@pytest.mark.usefixtures("configured")
def test_one_button_offers_only_real_pull_requests_and_shows_the_agreement(
    review_desk: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = MagicMock()
    monkeypatch.setattr("flaskehals.services.backend.run_review_agents", run)
    at = open_review_desk(review_desk)

    assert not run_agents_button(at).disabled
    assert at.selectbox[0].options == ["#42 Real PR"]
    table = at.dataframe[0].value
    seeded_row = table[table["#"] == 9011].iloc[0]
    assert (seeded_row["Agents"], seeded_row["Review level"]) == (
        "4/5 (80%)",
        LIGHT_REVIEW,
    )
    assert table[table["#"] == 42].iloc[0]["Agents"] == ""
    run.assert_not_called()


@pytest.mark.usefixtures("configured")
def test_pressing_run_agents_reviews_the_chosen_pull_request(
    review_desk: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = MagicMock(return_value=tuple(verdicts()))
    monkeypatch.setattr("flaskehals.services.backend.run_review_agents", run)
    at = open_review_desk(review_desk)

    run_agents_button(at).click().run()

    assert run.call_args.args[:2] == (42, "Real PR")
    assert "#42: 5/5 (100%)." in [s.value for s in at.success]


@pytest.mark.usefixtures("neo4j_env")
def test_the_button_is_disabled_and_names_the_missing_settings(
    review_desk: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("OPENROUTER_API_KEY", "GITHUB_TOKEN", "GITHUB_REPOSITORY"):
        monkeypatch.delenv(name, raising=False)
    at = open_review_desk(review_desk)
    button = run_agents_button(at)
    assert button.disabled
    assert "OPENROUTER_API_KEY" in button.help
    assert "GITHUB_TOKEN" in button.help
