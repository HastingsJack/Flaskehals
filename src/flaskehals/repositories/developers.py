"""Developer overview: the read-only Neo4j query.

Workload definitions (see features/developer-dashboard.feature):
- open pull requests: open PRs the developer authored (drafts included)
- review assignments: open PRs the developer is assigned to review
- assigned tasks: approved tasks assigned to the developer, whether or not
  they have a pull request
- merge statistics (see features/dashboard/developer-merge-statistics.feature),
  over the rolling window of ``days`` ending now:
  - authored and merged: PRs the developer authored that were merged
  - commented and merged: merged PRs the developer wrote a comment on, other
    than their own. Comments are attributed to the PR's reviewer label by the
    sync (WROTE), not to the GitHub login, so that relationship is used.
  Each PR is counted once.
"""

from typing import LiteralString

from neo4j import Driver

from flaskehals.domain.developers import DeveloperOverview, MergeStats

WORKLOAD_COLUMNS: LiteralString = """
COUNT { (d)-[:AUTHORED]->(:PullRequest {state: 'open'}) } AS open_pull_requests,
       COUNT { (d)-[:ASSIGNED_TO_REVIEW]->(:PullRequest {state: 'open'}) }
           AS review_assignments,
       COUNT { (d)-[:ASSIGNED_TO]->(:Task {status: 'approved'}) } AS assigned_tasks"""

MERGE_STATS_COLUMNS: LiteralString = """
COUNT { (d)-[:AUTHORED]->(p:PullRequest)
        WHERE p.merged_at >= datetime() - duration({days: $days}) }
    AS authored_merged,
COUNT { MATCH (d)-[:WROTE]->(:Comment)-[:ON]->(p:PullRequest)
        WHERE p.merged_at >= datetime() - duration({days: $days})
          AND NOT (d)-[:AUTHORED]->(p)
        RETURN DISTINCT p } AS commented_merged"""

_DEVELOPER_OVERVIEW: LiteralString = f"""
MATCH (d:Developer)
RETURN d.name AS name,
       d.picture AS picture,
       d.role AS role,
       d.experience_level AS experience_level,
       {WORKLOAD_COLUMNS},
       {MERGE_STATS_COLUMNS}
ORDER BY toLower(d.name), d.name
"""


def fetch_developer_overview(driver: Driver, days: int) -> list[DeveloperOverview]:
    """Return every developer with workload counts (zero when no work).

    ``days`` is the rolling window of the merged counts only.
    """
    records, _, _ = driver.execute_query(_DEVELOPER_OVERVIEW, days=days)
    return [
        DeveloperOverview(
            name=record["name"],
            picture=record["picture"],
            open_pull_requests=record["open_pull_requests"],
            review_assignments=record["review_assignments"],
            assigned_tasks=record["assigned_tasks"],
            role=record["role"],
            experience_level=record["experience_level"],
            merge_stats=MergeStats(
                authored_merged=record["authored_merged"],
                commented_merged=record["commented_merged"],
            ),
        )
        for record in records
    ]
