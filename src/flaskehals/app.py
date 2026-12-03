"""Streamlit entry point.

Run with: uv run streamlit run src/flaskehals/app.py
"""

from collections.abc import Callable
from functools import partial
from typing import Concatenate

import streamlit as st
from dotenv import load_dotenv
from neo4j import Driver
from neo4j.exceptions import DriverError, Neo4jError

from flaskehals.auth import load_auth_config, verify_credentials
from flaskehals.bottleneck_view import render_bottlenecks
from flaskehals.bottlenecks import WaitingPullRequest, fetch_waiting_pull_requests
from flaskehals.dashboard import render_developer_overview
from flaskehals.db import (
    UNAVAILABLE_MESSAGE,
    DataStoreError,
    Neo4jConfig,
    load_neo4j_config,
    open_driver,
)
from flaskehals.developer_graph import DeveloperGraph, fetch_developer_graph
from flaskehals.developer_scoring import DeveloperProfile
from flaskehals.developers import DeveloperOverview, fetch_developer_overview
from flaskehals.github import GitHubClient, GitHubConfig, load_github_config
from flaskehals.reviewer_change import change_reviewer
from flaskehals.reviewer_chat import CHAT_TIMEOUT_SECONDS
from flaskehals.reviewer_reassignment import reassign_reviewer
from flaskehals.reviewer_recommendations import fetch_recommendations
from flaskehals.specification import (
    OpenRouterConfig,
    generate_specification,
    load_openrouter_config,
    request_completion,
)
from flaskehals.status_charts import WINDOW_KEY, render_status_charts
from flaskehals.status_overview import MAX_DAYS, StatusOverview, fetch_status_overview
from flaskehals.sync import SyncResult, sync_from_github
from flaskehals.sync_view import render_sync_button
from flaskehals.task_creation_page import keep_draft_state, render_task_creation
from flaskehals.task_overview_page import render_task_overview
from flaskehals.task_reassignment import reassign_task_and_labels
from flaskehals.task_services import TaskServices
from flaskehals.tasks import (
    fetch_developer_profiles,
    fetch_tasks,
    reassign_task,
    save_approved_task,
)
from flaskehals.theme import apply_background

AUTH_KEY = "authenticated"
ERROR_KEY = "login_error"
LOGIN_ERROR_MESSAGE = "Invalid username or password."
CONFIG_ERROR_MESSAGE = (
    "Authentication is not configured. Set AUTH_USERNAME and AUTH_PASSWORD_HASH."
)
GITHUB_CONFIG_ERROR_MESSAGE = (
    "GitHub is not configured. Set GITHUB_TOKEN and GITHUB_REPOSITORY."
)
NEO4J_CONFIG_ERROR_MESSAGE = (
    "Neo4j is not configured. Set NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD."
)


@st.cache_resource
def get_driver(config: Neo4jConfig) -> Driver:
    """One driver per session of the server, shared by every page run."""
    return open_driver(config)


def neo4j_call[**P, T](
    work: Callable[Concatenate[Driver, P], T], *args: P.args, **kwargs: P.kwargs
) -> T:
    """Run ``work(driver, *args)``, turning driver failures into DataStoreError."""
    config = load_neo4j_config()
    if config is None:
        raise DataStoreError(NEO4J_CONFIG_ERROR_MESSAGE)
    try:
        return work(get_driver(config), *args, **kwargs)
    except (Neo4jError, DriverError) as exc:
        raise DataStoreError(UNAVAILABLE_MESSAGE) from exc


def require_github_config() -> GitHubConfig:
    config = load_github_config()
    if config is None:
        raise DataStoreError(GITHUB_CONFIG_ERROR_MESSAGE)
    return config


def load_developers(days: int) -> list[DeveloperOverview] | None:
    """Fetch developers from Neo4j, or show an error and return None."""
    try:
        return neo4j_call(fetch_developer_overview, days)
    except DataStoreError as exc:
        st.error(str(exc))
        return None


def load_developer_graph(name: str) -> DeveloperGraph | None:
    return neo4j_call(fetch_developer_graph, name)


def load_developer_profiles() -> list[DeveloperProfile]:
    return neo4j_call(fetch_developer_profiles)


def load_waiting_pull_requests() -> list[WaitingPullRequest]:
    return neo4j_call(fetch_waiting_pull_requests)


def load_status_overview(days: int, developer: str | None) -> StatusOverview:
    return neo4j_call(fetch_status_overview, days, developer)


def reassign_reviewer_on_github(
    task_id: str, pr_number: int, new_reviewer: str, expected_current: str
) -> None:
    """Change the reviewer in GitHub and Neo4j. Needs GITHUB_TOKEN to be set."""
    with GitHubClient(require_github_config()) as client:
        neo4j_call(
            reassign_reviewer,
            client,
            task_id,
            pr_number,
            new_reviewer,
            expected_current,
        )


def _complete(config: OpenRouterConfig, messages: list[dict[str, str]]) -> str:
    return request_completion(config, messages, "recommendation")


def _chat_complete(config: OpenRouterConfig, messages: list[dict[str, str]]) -> str:
    return request_completion(
        config, messages, "assistant", timeout=CHAT_TIMEOUT_SECONDS
    )


def change_reviewer_on_github(
    pr_number: int, new_reviewer: str, expected_current: str
) -> None:
    """Change the reviewer label on GitHub and the reviewer in Neo4j."""
    with GitHubClient(require_github_config()) as client:
        neo4j_call(change_reviewer, client, pr_number, new_reviewer, expected_current)


def sync_now() -> SyncResult:
    return neo4j_call(sync_from_github, require_github_config())


def reassign_task_on_github(
    task_id: str, new_developer: str, expected_current: str
) -> None:
    """Re-assign the task and update the dev: label of its open pull requests."""
    with GitHubClient(require_github_config()) as client:
        neo4j_call(
            reassign_task_and_labels, client, task_id, new_developer, expected_current
        )


def build_task_services() -> TaskServices:
    openrouter = load_openrouter_config()
    return TaskServices(
        generate=partial(generate_specification, openrouter) if openrouter else None,
        complete=(partial(_complete, openrouter) if openrouter else None),
        load_profiles=partial(neo4j_call, fetch_developer_profiles),
        save_task=partial(neo4j_call, save_approved_task),
        load_tasks=partial(neo4j_call, fetch_tasks),
        reassign_task=(
            reassign_task_on_github
            if load_github_config()
            else partial(neo4j_call, reassign_task)
        ),
        github_labels=load_github_config() is not None,
        load_recommendations=partial(neo4j_call, fetch_recommendations),
        reassign_reviewer=(
            reassign_reviewer_on_github if load_github_config() else None
        ),
    )


def render_login() -> None:
    st.title("Flaskehals")
    st.subheader("Log in")

    with st.form("login_form"):
        username = st.text_input("Username", key="login_username")
        password = st.text_input("Password", type="password", key="login_password")
        submitted = st.form_submit_button("Log in")

    if submitted:
        config = load_auth_config()
        if config is not None and verify_credentials(config, username, password):
            st.session_state[AUTH_KEY] = True
            st.session_state.pop(ERROR_KEY, None)
            st.rerun()
        else:
            st.session_state[ERROR_KEY] = LOGIN_ERROR_MESSAGE

    if ERROR_KEY in st.session_state:
        st.error(st.session_state[ERROR_KEY])


def render_dashboard() -> None:
    st.title("Dashboard")
    github_ready = load_github_config() is not None
    render_sync_button(sync_now if github_ready else None)
    # The slider is drawn after the developers are loaded, so read its value
    # from session state. On the first run it does not exist yet: use its default.
    days = st.session_state.get(WINDOW_KEY, MAX_DAYS)
    developers = load_developers(days)
    if developers is not None:
        openrouter = load_openrouter_config()
        render_bottlenecks(
            load_waiting_pull_requests,
            load_developer_profiles,
            partial(_chat_complete, openrouter) if openrouter else None,
            change_reviewer_on_github if github_ready else None,
        )
        render_status_charts([d.name for d in developers], load_status_overview)
        render_developer_overview(developers, load_developer_graph, days)


def render_new_task() -> None:
    render_task_creation(build_task_services())


def render_tasks() -> None:
    render_task_overview(build_task_services())


def build_pages() -> list[st.Page]:
    """The single definition of the application's pages: titles and URL paths."""
    return [
        st.Page(
            render_dashboard, title="Dashboard", url_path="dashboard", default=True
        ),
        st.Page(render_new_task, title="New task", url_path="new-task"),
        st.Page(render_tasks, title="Tasks", url_path="tasks"),
    ]


def render_app() -> None:
    page = st.navigation(build_pages())
    if st.sidebar.button("Log out"):
        st.session_state.clear()
        st.rerun()
    keep_draft_state()
    page.run()


def main() -> None:
    # Load a local .env if present. Real environment variables take precedence.
    load_dotenv()
    apply_background()

    # Re-check config on every run: if it disappears, existing sessions lose
    # access too. Show no login form at all when it's missing.
    if load_auth_config() is None:
        st.session_state.clear()
        st.error(CONFIG_ERROR_MESSAGE)
        st.stop()

    if st.session_state.get(AUTH_KEY) is True:
        render_app()
    else:
        render_login()


main()
