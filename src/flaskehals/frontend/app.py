"""Streamlit entry point.

Run with: uv run streamlit run src/flaskehals/frontend/app.py
"""

import streamlit as st
from dotenv import load_dotenv

from flaskehals.domain.developers import DeveloperOverview
from flaskehals.domain.errors import DataStoreError
from flaskehals.frontend.bottleneck_view import render_bottlenecks
from flaskehals.frontend.dashboard import render_developer_overview
from flaskehals.frontend.review_flow_view import render_review_flow
from flaskehals.frontend.status_charts import render_status_charts
from flaskehals.frontend.sync_view import render_sync_button
from flaskehals.frontend.task_creation_page import (
    keep_draft_state,
    render_task_creation,
)
from flaskehals.frontend.task_overview_page import render_task_overview
from flaskehals.frontend.theme import apply_background
from flaskehals.services import backend
from flaskehals.services.auth import load_auth_config, verify_credentials

AUTH_KEY = "authenticated"
ERROR_KEY = "login_error"
LOGIN_ERROR_MESSAGE = "Invalid username or password."
CONFIG_ERROR_MESSAGE = (
    "Authentication is not configured. Set AUTH_USERNAME and AUTH_PASSWORD_HASH."
)


def load_developers() -> list[DeveloperOverview] | None:
    """Fetch developers from Neo4j, or show an error and return None."""
    try:
        return backend.load_developer_overview()
    except DataStoreError as exc:
        st.error(str(exc))
        return None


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


def render_review_desk() -> None:
    st.title("Review Desk")
    github_ready = backend.github_configured()
    render_sync_button(backend.sync_now if github_ready else None)
    render_bottlenecks(
        backend.load_waiting_pull_requests,
        backend.load_developer_profiles,
        backend.chat_completion(),
        backend.change_reviewer_on_github if github_ready else None,
        backend.run_review_agents,
        backend.review_agent_missing_settings(),
    )
    render_review_flow(backend.load_stage_pull_requests)


def render_developers() -> None:
    st.title("Developers")
    developers = load_developers()
    if developers is not None:
        render_status_charts([d.name for d in developers], backend.load_status_overview)
        render_developer_overview(developers, backend.load_developer_graph)


def build_pages() -> list[st.Page]:
    """The single definition of the application's pages: titles and URL paths."""
    return [
        st.Page(
            render_developers, title="Developers", url_path="developers", default=True
        ),
        st.Page(render_review_desk, title="Review Desk", url_path="review-desk"),
        st.Page(render_task_creation, title="New task", url_path="new-task"),
        st.Page(render_task_overview, title="Tasks", url_path="tasks"),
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
