"""A stored reviewer recommendation for a task's pull request."""

from dataclasses import dataclass

from flaskehals.domain.developer_scoring import DeveloperScore


@dataclass(frozen=True)
class PreviousReviewer:
    reviewer: str
    assigned_at: str
    unassigned_at: str


@dataclass(frozen=True)
class ReviewerRecommendation:
    task_id: str
    pr_number: int
    pr_url: str
    developer: str  # the task's developer when the recommendation was made
    reviewer: str | None  # None when no suitable reviewer was found
    notice: str | None
    candidates: tuple[DeveloperScore, ...]  # same type task assignment uses
    created_at: str
    labelled: bool  # labels written to GitHub
    pr_state: str | None = None  # "open"/"closed" as last synced; None if unknown
    # Chronological. ``reviewer`` is the current one; the original
    # recommendation is previous_reviewers[0] when there are any.
    previous_reviewers: tuple[PreviousReviewer, ...] = ()
    reasoning: str | None = None  # the language model's reasons, when it decided

    @property
    def recommended_reviewer(self) -> str | None:
        """Who the scoring originally recommended, whoever reviews now."""
        if self.previous_reviewers:
            return self.previous_reviewers[0].reviewer
        return self.reviewer
