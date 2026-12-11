"""Which review stage a pull request is in, and how long it spent in each stage.

See features/dashboard/review-stages.feature.

All times are hours since the pull request was created. The query calculates
them, so the rules take plain numbers and need no clock in the tests.
"""

from dataclasses import dataclass
from enum import StrEnum

from flaskehals.domain.interpretation import (
    READY_FOR_REVIEW,
    ReviewOutcome,
    is_ready_marker,
)


class Stage(StrEnum):
    FIRST_REVIEW = "Waiting for first review"
    REWORK = "In rework"
    RE_REVIEW = "Waiting for re-review"
    MERGE = "Waiting for merge"


# In rework it is the author's turn, so the review process is not what waits.
WAITING_STAGES = frozenset({Stage.FIRST_REVIEW, Stage.RE_REVIEW, Stage.MERGE})
LATER_STAGES = (Stage.REWORK, Stage.RE_REVIEW, Stage.MERGE)


@dataclass(frozen=True)
class ReviewEvent:
    hours: float
    kind: str  # an outcome from ReviewOutcome, or READY_FOR_REVIEW


@dataclass(frozen=True)
class StagePullRequest:
    number: int
    title: str
    author: str | None
    reviewer: str | None
    merged: bool
    lines: int
    # From creation to the merge, or to now while the pull request is open.
    age_hours: float
    # From creation to now, so the time window can be placed on its history.
    created_hours_ago: float
    events: tuple[ReviewEvent, ...]


@dataclass(frozen=True)
class StagePeriod:
    """One stay in a stage, in hours since the pull request was created."""

    stage: Stage
    start: float
    end: float


@dataclass(frozen=True)
class StageHistory:
    pull_request: StagePullRequest
    periods: tuple[StagePeriod, ...]
    rounds: int

    @property
    def merged(self) -> bool:
        return self.pull_request.merged

    @property
    def stage(self) -> Stage:
        """The stage it is in now, or the last one before the merge."""
        return self.periods[-1].stage

    @property
    def hours_in_stage(self) -> float:
        last = self.periods[-1]
        return last.end - last.start

    @property
    def hours(self) -> dict[Stage, float]:
        return self.hours_between(0.0, self.pull_request.age_hours)

    def hours_between(self, start: float, end: float) -> dict[Stage, float]:
        """Hours per stage that fall between ``start`` and ``end``."""
        hours = dict.fromkeys(Stage, 0.0)
        for period in self.periods:
            overlap = min(period.end, end) - max(period.start, start)
            hours[period.stage] += max(overlap, 0.0)
        return hours


@dataclass(frozen=True)
class OpenStage:
    stage: Stage
    count: int
    longest_hours: float | None


@dataclass(frozen=True)
class StageTime:
    stage: Stage
    hours: float
    share: float


def review_event(hours: float, outcome: str | None, body: str) -> ReviewEvent | None:
    """The event a comment stands for, or None for an ordinary comment."""
    if outcome is not None:
        return ReviewEvent(hours, outcome)
    if is_ready_marker(body):
        return ReviewEvent(hours, READY_FOR_REVIEW)
    return None


def next_stage(stage: Stage, kind: str) -> Stage:
    if kind == ReviewOutcome.CHANGES_REQUESTED:
        return Stage.REWORK
    if kind == ReviewOutcome.APPROVED:
        return Stage.MERGE
    if kind == READY_FOR_REVIEW and stage == Stage.REWORK:
        return Stage.RE_REVIEW
    return stage


def stage_history(pull_request: StagePullRequest) -> StageHistory:
    """Walk through the events in time order and record each stay in a stage."""
    # A comment after the merge does not change the pull request's history.
    events = sorted(
        (e for e in pull_request.events if e.hours <= pull_request.age_hours),
        key=lambda e: e.hours,
    )
    periods = []
    stage, since = Stage.FIRST_REVIEW, 0.0
    for event in events:
        new_stage = next_stage(stage, event.kind)
        if new_stage != stage:
            periods.append(StagePeriod(stage, since, event.hours))
            stage, since = new_stage, event.hours
    periods.append(StagePeriod(stage, since, pull_request.age_hours))
    rounds = sum(e.kind == ReviewOutcome.CHANGES_REQUESTED for e in events)
    return StageHistory(pull_request, tuple(periods), rounds)


def is_stuck_in_stage(history: StageHistory, stuck_hours: float) -> bool:
    return (
        not history.merged
        and history.stage in WAITING_STAGES
        and history.hours_in_stage > stuck_hours
    )


def after_first_review(histories: list[StageHistory]) -> list[StageHistory]:
    """Open pull requests past their first review, longest in their stage first.

    Those still waiting for a first review are in the bottleneck waiting list,
    so they are left out here to avoid showing them twice.
    """
    later = [h for h in histories if not h.merged and h.stage in LATER_STAGES]
    return sorted(later, key=lambda h: (-h.hours_in_stage, h.pull_request.number))


def count_later_stages(open_later: list[StageHistory]) -> list[OpenStage]:
    result = []
    for stage in LATER_STAGES:
        hours = [h.hours_in_stage for h in open_later if h.stage == stage]
        result.append(OpenStage(stage, len(hours), max(hours, default=None)))
    return result


def time_in_window(
    histories: list[StageHistory], window_hours: float
) -> list[StageTime]:
    """Hours per stage spent inside the last ``window_hours``, by every pull request.

    Time before the window is cut off, so a pull request that was created long
    ago only counts with its most recent hours.
    """
    totals = dict.fromkeys(Stage, 0.0)
    for history in histories:
        pr = history.pull_request
        window_start = pr.created_hours_ago - window_hours
        for stage, hours in history.hours_between(window_start, pr.age_hours).items():
            totals[stage] += hours
    total = sum(totals.values())
    return [
        StageTime(stage, hours, hours / total if total else 0.0)
        for stage, hours in totals.items()
    ]


def busiest_stage(times: list[StageTime]) -> Stage | None:
    busiest = max(times, key=lambda t: t.share, default=None)
    return busiest.stage if busiest and busiest.share > 0 else None
