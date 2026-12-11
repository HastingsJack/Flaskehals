"""Scenarios from features/dashboard/reviewer-chat.feature (changing a reviewer)."""

from typing import Any

import httpx
import pytest
from fake_github import FakeGitHub, pr_json
from neo4j.exceptions import ServiceUnavailable

from flaskehals.domain.errors import ReviewerReassignmentError
from flaskehals.domain.reviewer_rules import check_pull_request_reviewer_change
from flaskehals.services import reviewer_change as module
from flaskehals.services.reviewer_change import change_reviewer

STATE = {
    "state": "open",
    "seeded": False,
    "author": "Hans",
    "current": "Peter",
    "target": "Karen",
}


def test_a_valid_change_is_accepted() -> None:
    check_pull_request_reviewer_change(STATE, "Karen", "Peter")


def test_a_pull_request_without_reviewer_can_get_one() -> None:
    check_pull_request_reviewer_change({**STATE, "current": None}, "Karen", "")


@pytest.mark.parametrize(
    ("state", "new", "expected", "message"),
    [
        (None, "Karen", "Peter", "no longer exists"),
        ({**STATE, "seeded": True}, "Karen", "Peter", "demo data"),
        ({**STATE, "state": "closed"}, "Karen", "Peter", "not open"),
        (STATE, "Karen", "Ole", "now Peter"),
        (STATE, "Peter", "Peter", "already the reviewer"),
        (STATE, "Hans", "Peter", "cannot review it"),
        ({**STATE, "target": None}, "Nobody", "Peter", "does not exist"),
    ],
)
def test_changes_that_are_not_allowed_are_refused(
    state: dict[str, Any] | None, new: str, expected: str, message: str
) -> None:
    with pytest.raises(ReviewerReassignmentError, match=message):
        check_pull_request_reviewer_change(state, new, expected)


class Neo4j:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.validate_error: Exception | None = None
        self.save_error: Exception | None = None
        self.saved: list[tuple[object, ...]] = []
        monkeypatch.setattr(module, "_validate", self.validate)
        monkeypatch.setattr(module, "save_pull_request_reviewer", self.save)

    def validate(self, driver: object, *args: object) -> None:
        if self.validate_error:
            raise self.validate_error

    def save(self, driver: object, *args: object) -> None:
        if self.save_error:
            raise self.save_error
        self.saved.append(args)


@pytest.fixture
def neo4j(monkeypatch: pytest.MonkeyPatch) -> Neo4j:
    return Neo4j(monkeypatch)


def github(**overrides: object) -> FakeGitHub:
    return FakeGitHub([pr_json(7, ("dev:Hans", "reviewer:Peter", "bug"), **overrides)])


def run(gh: FakeGitHub) -> None:
    with gh.client() as client:
        change_reviewer(None, client, 7, "Karen", "Peter")  # type: ignore[arg-type]


def test_only_the_reviewer_label_is_changed_then_saved(neo4j: Neo4j) -> None:
    gh = github()
    run(gh)
    assert gh.label_edits == [
        ("add", 7, ["reviewer:Karen"]),
        ("remove", 7, "reviewer:Peter"),
    ]
    assert neo4j.saved == [(7, "Karen", "Peter")]


def test_a_closed_pull_request_is_refused_without_changes(neo4j: Neo4j) -> None:
    gh = github(state="closed")
    with pytest.raises(ReviewerReassignmentError, match="not open"):
        run(gh)
    assert gh.label_edits == [] and neo4j.saved == []


def test_a_refused_change_never_touches_github(neo4j: Neo4j) -> None:
    neo4j.validate_error = ReviewerReassignmentError("demo data")
    gh = github()
    with pytest.raises(ReviewerReassignmentError):
        run(gh)
    assert gh.requests == []


def test_neo4j_down_before_the_change_never_touches_github(neo4j: Neo4j) -> None:
    neo4j.validate_error = ServiceUnavailable("down")
    gh = github()
    with pytest.raises(ReviewerReassignmentError, match="Neo4j"):
        run(gh)
    assert gh.requests == []


def test_a_github_failure_leaves_neo4j_unchanged(neo4j: Neo4j) -> None:
    gh = github()
    gh.override = lambda request: httpx.Response(500, json={"message": "boom"})
    with pytest.raises(ReviewerReassignmentError, match="GitHub failed"):
        run(gh)
    assert neo4j.saved == []


@pytest.mark.parametrize(
    "error",
    [ServiceUnavailable("down"), ReviewerReassignmentError("The reviewer is now X.")],
)
def test_a_failed_save_restores_the_label(neo4j: Neo4j, error: Exception) -> None:
    neo4j.save_error = error
    gh = github()
    with pytest.raises(ReviewerReassignmentError):
        run(gh)
    assert gh.label_edits == [
        ("add", 7, ["reviewer:Karen"]),
        ("remove", 7, "reviewer:Peter"),
        ("remove", 7, "reviewer:Karen"),  # undo
        ("add", 7, ["reviewer:Peter"]),
    ]
