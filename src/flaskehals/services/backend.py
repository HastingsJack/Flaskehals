"""What the Streamlit pages call: one place that opens the Neo4j driver, checks
the configuration and wires repositories, GitHub and the language model together.

Modules are used as ``module.function(...)`` so that every call looks the
function up when it runs, which is also what lets tests replace it.
"""

from collections.abc import Callable, Sequence
from functools import cache, partial
from typing import Concatenate

from neo4j import Driver
from neo4j.exceptions import DriverError, Neo4jError

from flaskehals.domain.bottlenecks import WaitingPullRequest
from flaskehals.domain.developer_graph import DeveloperGraph
from flaskehals.domain.developer_scoring import (
    AssignmentResult,
    DeveloperProfile,
    recommend_developer,
)
from flaskehals.domain.developers import DeveloperOverview
from flaskehals.domain.errors import DataStoreError, SpecificationError
from flaskehals.domain.models import NewTask, Task
from flaskehals.domain.review_agents import AGENTS, AgentVerdict
from flaskehals.domain.review_stages import StagePullRequest
from flaskehals.domain.reviewer_chat import CHAT_TIMEOUT_SECONDS
from flaskehals.domain.reviewer_recommendation import ReviewerRecommendation
from flaskehals.domain.status_overview import StatusOverview
from flaskehals.domain.time_window import WINDOW_DAYS
from flaskehals.integrations import github, openrouter, specification
from flaskehals.repositories import (
    bottlenecks,
    db,
    developer_graph,
    developers,
    review_stages,
    reviewer_recommendations,
    status_overview,
    tasks,
)
from flaskehals.services import (
    agent_review,
    reviewer_change,
    reviewer_reassignment,
    sync,
    task_reassignment,
)
from flaskehals.services.llm_recommendation import Complete, decide_with_llm

GITHUB_CONFIG_ERROR_MESSAGE = (
    "GitHub is not configured. Set GITHUB_TOKEN and GITHUB_REPOSITORY."
)
DIFF_ERROR_MESSAGE = "Could not read the diff from GitHub. Try again later."
SPECIFICATION_CONFIG_ERROR_MESSAGE = (
    "Specification generation is not configured. Set OPENROUTER_API_KEY."
)
NEO4J_CONFIG_ERROR_MESSAGE = (
    "Neo4j is not configured. Set NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD."
)


@cache
def get_driver(config: db.Neo4jConfig) -> Driver:
    """One driver per configuration, shared by every page run."""
    return db.open_driver(config)


def neo4j_call[**P, T](
    work: Callable[Concatenate[Driver, P], T], *args: P.args, **kwargs: P.kwargs
) -> T:
    """Run ``work(driver, *args)``, turning driver failures into DataStoreError."""
    config = db.load_neo4j_config()
    if config is None:
        raise DataStoreError(NEO4J_CONFIG_ERROR_MESSAGE)
    try:
        return work(get_driver(config), *args, **kwargs)
    except (Neo4jError, DriverError) as exc:
        raise DataStoreError(db.UNAVAILABLE_MESSAGE) from exc


def require_github_config() -> github.GitHubConfig:
    config = github.load_github_config()
    if config is None:
        raise DataStoreError(GITHUB_CONFIG_ERROR_MESSAGE)
    return config


def github_configured() -> bool:
    return github.load_github_config() is not None


def load_developer_overview() -> list[DeveloperOverview]:
    return neo4j_call(developers.fetch_developer_overview, WINDOW_DAYS)


def load_developer_graph(name: str) -> DeveloperGraph | None:
    return neo4j_call(developer_graph.fetch_developer_graph, name)


def load_developer_profiles() -> list[DeveloperProfile]:
    return neo4j_call(tasks.fetch_developer_profiles)


def load_waiting_pull_requests() -> list[WaitingPullRequest]:
    return neo4j_call(bottlenecks.fetch_waiting_pull_requests)


def load_status_overview(developer: str | None) -> StatusOverview:
    return neo4j_call(status_overview.fetch_status_overview, WINDOW_DAYS, developer)


def load_stage_pull_requests() -> list[StagePullRequest]:
    return neo4j_call(review_stages.fetch_stage_pull_requests, WINDOW_DAYS)


def sync_now() -> sync.SyncResult:
    return neo4j_call(sync.sync_from_github, require_github_config())


def review_agent_missing_settings() -> list[str]:
    missing = []
    if openrouter.load_openrouter_config() is None:
        missing.append(openrouter.API_KEY_ENV)
    if not github_configured():
        missing += [github.TOKEN_ENV, github.REPOSITORY_ENV]
    return missing


def run_review_agents(
    number: int, title: str, on_progress: agent_review.OnProgress
) -> tuple[AgentVerdict, ...]:
    """Let the five agents review a real pull request and store their results."""
    configs = openrouter.load_review_agent_configs(len(AGENTS))
    if configs is None:
        raise DataStoreError("OpenRouter is not configured. Set OPENROUTER_API_KEY.")
    with github.GitHubClient(require_github_config()) as client:
        try:
            return neo4j_call(
                agent_review.review_pull_request,
                client,
                number,
                title,
                [
                    partial(openrouter.request_completion, c, purpose="review agent")
                    for c in configs
                ],
                on_progress,
            )
        except github.GitHubError as exc:
            raise DataStoreError(DIFF_ERROR_MESSAGE) from exc


def chat_completion() -> Complete | None:
    """The reviewer chat's model, or None when no OpenRouter key is configured."""
    config = openrouter.load_openrouter_config()
    if config is None:
        return None
    return partial(
        openrouter.request_completion,
        config,
        purpose="assistant",
        timeout=CHAT_TIMEOUT_SECONDS,
    )


def change_reviewer_on_github(
    pr_number: int, new_reviewer: str, expected_current: str
) -> None:
    """Change the reviewer label on GitHub and the reviewer in Neo4j."""
    with github.GitHubClient(require_github_config()) as client:
        neo4j_call(
            reviewer_change.change_reviewer,
            client,
            pr_number,
            new_reviewer,
            expected_current,
        )


def reassign_reviewer_on_github(
    task_id: str, pr_number: int, new_reviewer: str, expected_current: str
) -> None:
    """Change the reviewer in GitHub and Neo4j. Needs GITHUB_TOKEN to be set."""
    with github.GitHubClient(require_github_config()) as client:
        neo4j_call(
            reviewer_reassignment.reassign_reviewer,
            client,
            task_id,
            pr_number,
            new_reviewer,
            expected_current,
        )


def reassign_task(task_id: str, new_developer: str, expected_current: str) -> None:
    """Re-assign the task. With GitHub configured, the dev: label of its open
    pull requests moves too; without it, only Neo4j changes."""
    if not github_configured():
        neo4j_call(tasks.reassign_task, task_id, new_developer, expected_current)
        return
    with github.GitHubClient(require_github_config()) as client:
        neo4j_call(
            task_reassignment.reassign_task_and_labels,
            client,
            task_id,
            new_developer,
            expected_current,
        )


def specification_configured() -> bool:
    return openrouter.load_openrouter_config() is not None


def generate_specification(
    title: str,
    description: str,
    current: str | None = None,
    feedback: str | None = None,
) -> str:
    """Raises SpecificationError, whose message is safe to show."""
    config = openrouter.load_openrouter_config()
    if config is None:
        raise SpecificationError(SPECIFICATION_CONFIG_ERROR_MESSAGE)
    return specification.generate_specification(
        config, title, description, current, feedback
    )


def recommend(
    title: str,
    specification: str,
    exclude: str | None = None,
    role: str = "developer",
    reviewers: Sequence[str] = (),
) -> AssignmentResult:
    """Recommend a developer (or, with ``role="reviewer"``, a reviewer).

    The rule-based ranking is computed first as evidence and as the fallback;
    the language model then makes the decision. A database failure becomes a
    notice, not a crash. ``reviewers`` review the task's open pull requests, so
    the model is nudged to prefer someone else as developer.
    """
    try:
        profiles = load_developer_profiles()
    except DataStoreError as exc:
        return AssignmentResult(scores=(), recommended=None, notice=str(exc))
    baseline = recommend_developer(profiles, title, specification, exclude)
    config = openrouter.load_openrouter_config()
    model = (
        partial(openrouter.request_completion, config, purpose="recommendation")
        if config
        else None
    )
    return decide_with_llm(
        model, role, profiles, title, specification, baseline, exclude, reviewers
    )


def save_task(task: NewTask) -> str:
    return neo4j_call(tasks.save_approved_task, task)


def load_tasks() -> list[Task]:
    return neo4j_call(tasks.fetch_tasks)


def load_recommendations() -> list[ReviewerRecommendation]:
    return neo4j_call(reviewer_recommendations.fetch_recommendations)
