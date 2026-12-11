"""One test per scenario in features/login.feature, driven via Streamlit's AppTest."""

from pathlib import Path

import pytest
from conftest import TEST_PASSWORD, TEST_USERNAME
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).parents[1] / "src" / "flaskehals" / "frontend" / "app.py")


@pytest.fixture(autouse=True)
def no_developers(neo4j_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Login tests don't care about developers; avoid touching a real Neo4j."""
    monkeypatch.setattr(
        "flaskehals.repositories.developers.fetch_developer_overview", lambda *a: []
    )


def run_app() -> AppTest:
    return AppTest.from_file(APP_PATH).run()


def on_login_page(at: AppTest) -> bool:
    return any(t.value == "Log in" for t in at.subheader) and not on_dashboard(at)


def on_dashboard(at: AppTest) -> bool:
    return any(t.value == "Developers" for t in at.title)


def log_out(at: AppTest) -> AppTest:
    return next(b for b in at.button if b.label == "Log out").click().run()


def submit_login(at: AppTest, username: str, password: str) -> AppTest:
    at.text_input(key="login_username").input(username)
    at.text_input(key="login_password").input(password)
    return at.button[0].click().run()


def log_in(at: AppTest) -> AppTest:
    submit_login(at, TEST_USERNAME, TEST_PASSWORD)
    assert on_dashboard(at)
    return at


@pytest.mark.usefixtures("auth_env")
def test_display_login_page_when_unauthenticated() -> None:
    at = run_app()
    assert on_login_page(at)
    assert not on_dashboard(at)
    assert not at.exception


@pytest.mark.usefixtures("auth_env")
def test_successfully_authenticate_with_valid_credentials() -> None:
    at = submit_login(run_app(), TEST_USERNAME, TEST_PASSWORD)
    assert at.session_state["authenticated"] is True
    assert on_dashboard(at)
    assert not at.error


@pytest.mark.usefixtures("auth_env")
@pytest.mark.parametrize(
    ("username", "password"),
    [("someone-else", TEST_PASSWORD), (TEST_USERNAME, "wrong password")],
    ids=["invalid-username", "invalid-password"],
)
def test_reject_invalid_credentials(username: str, password: str) -> None:
    at = submit_login(run_app(), username, password)
    assert "authenticated" not in at.session_state
    assert [e.value for e in at.error] == ["Invalid username or password."]
    assert on_login_page(at)


@pytest.mark.usefixtures("auth_env")
def test_maintain_authenticated_session() -> None:
    at = log_in(run_app())
    at.run()  # the application reruns
    assert at.session_state["authenticated"] is True
    assert on_dashboard(at)


@pytest.mark.usefixtures("auth_env")
def test_log_out() -> None:
    at = log_out(log_in(run_app()))
    assert "authenticated" not in at.session_state
    assert on_login_page(at)


@pytest.mark.usefixtures("auth_env")
def test_prevent_access_after_logout() -> None:
    at = log_out(log_in(run_app()))
    at.run()  # attempt to access the dashboard again
    assert on_login_page(at)
    assert not on_dashboard(at)


@pytest.mark.usefixtures("auth_env")
@pytest.mark.parametrize("missing", ["AUTH_USERNAME", "AUTH_PASSWORD_HASH"])
def test_handle_missing_configuration(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.delenv(missing)
    at = run_app()
    assert any("not configured" in e.value for e in at.error)
    assert not on_dashboard(at)
    assert not at.text_input  # no login form is offered
    assert not at.exception


@pytest.mark.usefixtures("auth_env")
def test_existing_session_denied_if_configuration_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    at = log_in(run_app())
    monkeypatch.delenv("AUTH_PASSWORD_HASH")
    at.run()
    assert not on_dashboard(at)
    assert "authenticated" not in at.session_state


def open_page(at: AppTest, url_path: str) -> AppTest:
    """Open a page by URL path (AppTest.switch_page only supports file pages)."""
    at._page_hash = next(
        h
        for h, info in at._registered_pages.items()
        if info.get("url_pathname") == url_path
    )
    return at.run()


@pytest.mark.usefixtures("auth_env")
def test_navigation_lists_all_pages_and_no_radio() -> None:
    at = log_in(run_app())
    titles = [info.get("page_name") for info in at._registered_pages.values()]
    assert titles == ["Developers", "Review Desk", "New task", "Tasks"]
    assert not at.radio


@pytest.mark.usefixtures("auth_env")
def test_developers_is_default_page() -> None:
    at = log_in(run_app())
    assert on_dashboard(at)


@pytest.mark.usefixtures("auth_env")
def test_each_page_has_its_own_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("flaskehals.repositories.tasks.fetch_tasks", lambda *a: [])
    monkeypatch.setattr(
        "flaskehals.repositories.reviewer_recommendations.fetch_recommendations",
        lambda *a: [],
    )
    at = log_in(run_app())
    at = open_page(at, "new-task")
    assert not on_dashboard(at)
    assert at.text_input(key="task_title")
    at = open_page(at, "tasks")
    assert [i.value for i in at.info] == ["No approved tasks yet."]
    at = open_page(at, "")
    assert on_dashboard(at)


@pytest.mark.usefixtures("auth_env")
def test_log_out_available_on_every_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("flaskehals.repositories.tasks.fetch_tasks", lambda *a: [])
    at = log_in(run_app())
    for path in ("new-task", "tasks", ""):
        at = open_page(at, path)
        assert any(b.label == "Log out" for b in at.sidebar.button)


@pytest.mark.usefixtures("auth_env")
def test_pages_require_authentication() -> None:
    at = run_app()
    assert not at._registered_pages or not at.sidebar.button
    assert on_login_page(at)


@pytest.mark.usefixtures("auth_env", "neo4j_env")
def test_review_tools_are_on_the_review_desk_not_on_developers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "flaskehals.repositories.developers.fetch_developer_overview", lambda *a: []
    )
    at = log_in(run_app())
    assert not at.subheader or "Review bottlenecks" not in [
        s.value for s in at.subheader
    ]
    assert "Sync now" not in [b.label for b in at.button]

    at = open_page(at, "review-desk")
    assert [t.value for t in at.title] == ["Review Desk"]
    assert "Review bottlenecks" in [s.value for s in at.subheader]
    assert "Sync now" in [b.label for b in at.button]
