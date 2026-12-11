"""Scenarios from features/dashboard/stuck-pr-suggestions.feature."""

from flaskehals.domain.bottlenecks import ReviewerQueue, WaitingPullRequest
from flaskehals.domain.developer_scoring import DeveloperProfile
from flaskehals.domain.stuck_suggestions import (
    NO_SUGGESTION,
    Suggestion,
    explanation_facts,
    suggest_all,
    suggest_reviewer,
)

STUCK = WaitingPullRequest(1, "Fix login form", "Hans", "Peter", 60)
FRESH = WaitingPullRequest(2, "Fix login form", "Hans", "Peter", 10)


def profile(name: str, load: int = 0, history: str = "") -> DeveloperProfile:
    return DeveloperProfile(
        name, review_assignments=load, experience_level="mid", history_texts=(history,)
    )


PEOPLE = [profile("Hans"), profile("Peter"), profile("Karen"), profile("Ole", 3)]


def test_the_current_reviewer_is_never_suggested() -> None:
    result = suggest_reviewer([profile("Peter"), profile("Karen", 5)], STUCK)
    assert result.recommended == "Karen"


def test_the_author_is_never_suggested_or_scored() -> None:
    result = suggest_reviewer(PEOPLE, STUCK)
    assert result.recommended != "Hans"
    assert "Hans" not in [score.name for score in result.scores]


def test_the_developer_with_the_least_workload_ranks_first() -> None:
    assert suggest_reviewer(PEOPLE, STUCK).recommended == "Karen"


def test_matching_history_decides_between_equally_busy_developers() -> None:
    people = [profile("Karen"), profile("Ole", 0, "login form validation")]
    assert suggest_reviewer(people, STUCK).recommended == "Ole"


def test_only_stuck_pull_requests_get_a_suggestion() -> None:
    suggestions = suggest_all(PEOPLE, [STUCK, FRESH], 48)
    assert list(suggestions) == [1]
    assert suggestions[1].text == "Karen"


def test_no_suitable_developer_says_so() -> None:
    nobody = [DeveloperProfile("Peter"), DeveloperProfile("Hans")]
    assert suggest_all(nobody, [STUCK], 48)[1].text == NO_SUGGESTION


def test_facts_state_waiting_time_queue_and_score_breakdown() -> None:
    suggestion = Suggestion(suggest_reviewer(PEOPLE, STUCK))
    queue = ReviewerQueue("Peter", 3, 72, True)
    text = "\n".join(explanation_facts(STUCK, queue, suggestion, 48))
    assert "waited 2.5d" in text
    assert "Peter has 3 pull request(s) waiting" in text
    assert "Suggested reviewer: Karen" in text
    assert "Relevant experience" in text


def test_facts_say_when_relevance_could_not_be_scored() -> None:
    people = [DeveloperProfile("Peter"), DeveloperProfile("Karen")]
    suggestion = Suggestion(suggest_reviewer(people, STUCK))
    facts = explanation_facts(STUCK, None, suggestion, 48)
    assert any("no history available" in fact for fact in facts)


def test_facts_for_a_pull_request_without_reviewer() -> None:
    pr = WaitingPullRequest(3, "Fix", "Hans", None, 99)
    facts = explanation_facts(pr, None, Suggestion(suggest_reviewer(PEOPLE, pr)), 48)
    assert "It has no reviewer." in facts


def stuck(number: int, hours: float) -> WaitingPullRequest:
    return WaitingPullRequest(number, "Fix login form", "Hans", "Peter", hours)


# Ole knows the work and is otherwise equally busy, so he wins every pull request alone.
EXPERT = [profile("Karen"), profile("Ole", 0, "login form"), profile("Peter")]


def test_one_reviewer_is_not_suggested_for_every_pull_request() -> None:
    waiting = [stuck(1, 90), stuck(2, 80), stuck(3, 70)]
    alone = {suggest_reviewer(EXPERT, pr).recommended for pr in waiting}
    assert alone == {"Ole"}
    spread = {s.text for s in suggest_all(EXPERT, waiting, 48).values()}
    assert len(spread) > 1


def test_earlier_suggestions_count_as_extra_workload_for_the_next() -> None:
    waiting = [stuck(1, 90), stuck(2, 80), stuck(3, 70)]
    suggestions = suggest_all(EXPERT, waiting, 48)
    assert [(s.text, s.earlier) for s in suggestions.values()] == [
        ("Ole", 0),
        ("Karen", 0),
        ("Ole", 1),  # the first suggestion to Ole is counted against him
    ]


def test_the_longest_waiting_pull_request_is_handled_first() -> None:
    suggestions = suggest_all(EXPERT, [stuck(2, 60), stuck(1, 90)], 48)
    assert list(suggestions) == [1, 2]
    assert suggestions[1].text == "Ole"


def test_the_same_data_gives_the_same_spread() -> None:
    waiting = [stuck(n, 100 - n) for n in range(1, 6)]
    assert suggest_all(EXPERT, waiting, 48) == suggest_all(EXPERT, waiting, 48)


def test_the_explanation_says_how_many_earlier_suggestions_were_counted() -> None:
    suggestion = Suggestion(suggest_reviewer(EXPERT, stuck(1, 90)), earlier=2)
    facts = explanation_facts(stuck(1, 90), None, suggestion, 48)
    assert any("2 earlier suggestion(s) for Ole" in fact for fact in facts)
