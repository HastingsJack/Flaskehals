"""Developer overview: workload and merge statistics per developer."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MergeStats:
    authored_merged: int = 0
    commented_merged: int = 0


@dataclass(frozen=True)
class DeveloperOverview:
    name: str
    picture: str | None
    open_pull_requests: int
    review_assignments: int
    assigned_tasks: int = 0
    merge_stats: MergeStats = MergeStats()
    role: str | None = None
    experience_level: str | None = None
