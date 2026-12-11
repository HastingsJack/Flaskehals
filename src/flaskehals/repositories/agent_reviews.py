"""Neo4j storage for the AI review agents' results (features/dashboard/ai-review-agents.feature)."""

from collections.abc import Sequence
from dataclasses import asdict
from typing import LiteralString

from neo4j import Driver

from flaskehals.domain.review_agents import AgentVerdict

# Seeded pull requests get their results from the seed, so only real ones match.
_REPLACE_AGENT_REVIEWS: LiteralString = """
MATCH (p:PullRequest {number: $number})
WHERE p.seeded IS NULL
OPTIONAL MATCH (p)-[:HAS_AGENT_REVIEW]->(old:AgentReview)
DETACH DELETE old
WITH DISTINCT p
UNWIND $verdicts AS row
CREATE (p)-[:HAS_AGENT_REVIEW]->(:AgentReview {
    agent: row.agent, verdict: row.verdict, reason: row.reason})
"""


def replace_agent_reviews(
    driver: Driver, number: int, verdicts: Sequence[AgentVerdict]
) -> None:
    driver.execute_query(
        _REPLACE_AGENT_REVIEWS,
        number=number,
        verdicts=[asdict(v) for v in verdicts],
    )
