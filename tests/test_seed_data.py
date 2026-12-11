"""Behaviour from features/data/developer-experience-profiles.feature."""

from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from flaskehals.seed import link_tasks
from flaskehals.seed_data import DEVOPS, TEAM, build_seed_data

NOW = datetime(2026, 12, 1, tzinfo=UTC)
SENIORS = {"Hans", "Niels"}
JUNIORS = {"Karen", "Ole"}


@pytest.fixture
def data():
    return build_seed_data(NOW)


def test_juniors_are_reviewed_by_seniors_and_review_seniors(data) -> None:
    junior_prs = [pr for pr in data.pull_requests if pr.author in JUNIORS]
    assert all(pr.reviewer in SENIORS for pr in junior_prs)
    assert any(
        pr.reviewer in JUNIORS for pr in data.pull_requests if pr.author in SENIORS
    )


def test_devops_developer_reviews_infrastructure_work_of_others(data) -> None:
    infrastructure = [
        pr for pr in data.pull_requests if pr.area == DEVOPS and pr.author != "Peter"
    ]
    assert infrastructure
    assert all(pr.reviewer == "Peter" for pr in infrastructure)


def test_invalid_experience_level_is_rejected() -> None:
    team = (replace(TEAM[0], experience_level="wizard"), *TEAM[1:])
    with pytest.raises(ValueError, match="wizard"):
        build_seed_data(NOW, team)


def test_seed_is_repeatable(data) -> None:
    assert build_seed_data(NOW) == data
    assert len({pr.github_id for pr in data.pull_requests}) == len(data.pull_requests)


def test_each_task_links_to_a_pull_request_of_its_assignee(data) -> None:
    tasks = [(f"t{i}", "Hans") for i in range(6)] + [("k", "Karen")]
    links = link_tasks(tasks, data.pull_requests)
    by_id = {pr.github_id: pr for pr in data.pull_requests}
    assert {task for task, _ in links} == {task for task, _ in tasks}
    for task_id, pr_id in links:
        expected = "Karen" if task_id == "k" else "Hans"
        assert by_id[pr_id].author == expected
    assert Counter(task for task, _ in links).most_common(1)[0][1] == 2
