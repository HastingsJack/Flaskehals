"""Suggested new reviewer for a stuck pull request, and the facts behind it.

No Streamlit code here. See features/dashboard/stuck-pr-suggestions.feature.

The suggestion is deterministic: it reuses the developer scoring. The chat only
reads the facts, so the language model can never change who is suggested.
"""

from collections import Counter
from dataclasses import dataclass, replace

from flaskehals.bottlenecks import (
    ReviewerQueue,
    WaitingPullRequest,
    format_waiting,
    is_stuck,
    longest_first,
)
from flaskehals.developer_scoring import (
    AssignmentResult,
    DeveloperProfile,
    recommend_developer,
)

NO_SUGGESTION = "No suggestion"


def suggest_reviewer(
    profiles: list[DeveloperProfile], pr: WaitingPullRequest
) -> AssignmentResult:
    """Rank everyone except the author. The current reviewer is never suggested.

    A pull request has no specification, so relevance is scored on its title only.
    """
    candidates = [profile for profile in profiles if profile.name != pr.author]
    return recommend_developer(candidates, pr.title, "", exclude=pr.reviewer)


@dataclass(frozen=True)
class Suggestion:
    result: AssignmentResult
    # Earlier suggestions to the same reviewer, counted as extra workload.
    earlier: int = 0

    @property
    def text(self) -> str:
        return self.result.recommended or NO_SUGGESTION


def suggest_all(
    profiles: list[DeveloperProfile],
    waiting: list[WaitingPullRequest],
    stuck_hours: float,
) -> dict[int, Suggestion]:
    """A suggestion for every stuck pull request, longest wait first.

    Each suggestion counts as one more review for that reviewer in the next ones,
    so one person is not suggested for everything.
    """
    extra: Counter[str] = Counter()
    suggestions: dict[int, Suggestion] = {}
    for pr in longest_first(waiting):
        if not is_stuck(pr, stuck_hours):
            continue
        loaded = [
            replace(p, review_assignments=p.review_assignments + extra[p.name])
            for p in profiles
        ]
        result = suggest_reviewer(loaded, pr)
        name = result.recommended
        suggestions[pr.number] = Suggestion(result, extra[name] if name else 0)
        if name:
            extra[name] += 1
    return suggestions


def explanation_facts(
    pr: WaitingPullRequest,
    queue: ReviewerQueue | None,
    suggestion: Suggestion,
    stuck_hours: float,
) -> list[str]:
    result = suggestion.result
    facts = [
        (
            f'Pull request #{pr.number} "{pr.title}" has waited '
            f"{format_waiting(pr.waiting_hours)} (stuck after {stuck_hours:g}h)."
        )
    ]
    if pr.reviewer is None:
        facts.append("It has no reviewer.")
    elif queue is not None:
        facts.append(
            f"{pr.reviewer} has {queue.waiting} pull request(s) waiting, "
            f"the longest for {format_waiting(queue.longest_hours)}."
        )
    if result.recommended is None:
        facts.append(result.notice or NO_SUGGESTION)
        return facts
    best = next(score for score in result.scores if score.name == result.recommended)
    facts.append(f"Suggested reviewer: {best.name}, score {best.total:.1f}/100.")
    if suggestion.earlier:
        facts.append(
            f"{suggestion.earlier} earlier suggestion(s) for {best.name} were counted "
            "as extra workload."
        )
    facts.extend(best.explanation)
    return facts
