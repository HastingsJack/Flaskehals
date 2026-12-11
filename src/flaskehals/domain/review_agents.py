"""The five AI review agents: their focus, their answers and how much they agree.

See features/dashboard/ai-review-agents.feature.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass

from flaskehals.domain.llm_reply import strip_code_fence

APPROVE = "approve"
CHANGES = "changes"
UNAVAILABLE = "unavailable"

FAST_TRACK = "Fast-track"
LIGHT_REVIEW = "Light review"
HUMAN_REVIEW = "Human review"

SECURITY = "Security"
MAX_REASON_CHARS = 300


@dataclass(frozen=True)
class Agent:
    name: str
    focus: str
    checklist: tuple[str, ...]
    # What is not a reason for "changes", so every agent has the same bar and
    # does not overlap with the others.
    not_a_problem: str


# The checklists are concrete so each agent judges its own area against this
# project, not with generic judgement, which keeps the agreement meaningful.
AGENTS = (
    Agent(
        SECURITY,
        "secrets, input validation, authentication, permissions and risky configuration",
        (
            (
                "Tokens, passwords or API keys written in code or committed files "
                "instead of read from environment variables."
            ),
            (
                "External input (GitHub data, webhook payloads, form fields, "
                "language-model answers) used without validation."
            ),
            "Cypher built with string formatting instead of query parameters.",
            "Credentials or internal details shown in error messages or logs.",
            (
                "Missing configuration that does not fail safely, or more access "
                "than the feature needs."
            ),
        ),
        "style, missing tests, or theoretical risks with no path from untrusted input",
    ),
    Agent(
        "Correctness",
        "logic errors, edge cases, error handling and regressions",
        (
            "Logic that does not do what the title says.",
            "Unhandled edge cases: empty lists, None, zero, missing labels.",
            (
                "Errors from GitHub, Neo4j or the language model that are swallowed "
                "or crash the page."
            ),
            "Changed behaviour that breaks existing callers.",
            "Off-by-one errors, wrong comparisons or wrong time zones.",
        ),
        "naming, style, missing tests, or performance that does not change results",
    ),
    Agent(
        "Testing",
        "whether the changes are covered by meaningful tests",
        (
            "New or changed behaviour has a pytest test in tests/.",
            "Tests check results and behaviour, not only that mocks were called.",
            "The error and edge cases of the change are tested.",
            "Tests do not need a real Neo4j, GitHub or network connection.",
        ),
        "missing tests for colours, layout or column names (the project does not "
        "test those), trivial code, or changes to documentation and configuration only",
    ),
    Agent(
        "Conventions",
        "the project's own rules",
        (
            (
                "Layers: frontend -> services -> repositories / integrations -> domain. "
                "Imports only point downwards, and pages never run Cypher or call GitHub."
            ),
            (
                "Repositories contain only Neo4j queries. Domain code has no Streamlit, "
                "Neo4j or HTTP."
            ),
            "Functions have type hints.",
            (
                "Configuration comes from environment variables, and .env.example is "
                "updated when configuration changes. No .env file or secrets committed."
            ),
            "Comments explain why, not what.",
        ),
        "formatting that the formatter handles, or personal style preferences",
    ),
    Agent(
        "Simplicity",
        "size, duplication, unnecessary abstraction and scope creep",
        (
            "The change does more than its title says (unrelated changes).",
            "Logic duplicated instead of reusing what exists.",
            "Classes, layers or abstractions with only one use.",
            "Clever code where simple code would do.",
            "New dependencies that are not needed.",
        ),
        "size alone when the change is focused, or choices that follow existing patterns",
    ),
)


@dataclass(frozen=True)
class AgentVerdict:
    agent: str
    verdict: str  # APPROVE, CHANGES or UNAVAILABLE
    reason: str


class InvalidAgentAnswerError(Exception):
    """The agent's answer cannot be used. The message is safe to show."""


def parse_verdict(agent: str, text: str) -> AgentVerdict:
    try:
        answer = json.loads(strip_code_fence(text))
    except json.JSONDecodeError as exc:
        raise InvalidAgentAnswerError("The answer was not the requested JSON.") from exc
    if not isinstance(answer, dict):
        raise InvalidAgentAnswerError("The answer was not the requested JSON.")
    verdict = answer.get("verdict")
    reason = answer.get("reason")
    if verdict not in (APPROVE, CHANGES):
        raise InvalidAgentAnswerError("The verdict was not approve or changes.")
    if not isinstance(reason, str) or not reason.strip():
        raise InvalidAgentAnswerError("The answer had no reason.")
    return AgentVerdict(agent, verdict, reason.strip()[:MAX_REASON_CHARS])


def approvals(verdicts: Sequence[AgentVerdict]) -> int:
    return sum(v.verdict == APPROVE for v in verdicts)


def format_agreement(verdicts: Sequence[AgentVerdict]) -> str:
    approved = approvals(verdicts)
    percent = round(100 * approved / len(AGENTS))
    return f"{approved}/{len(AGENTS)} ({percent}%)"


def review_level(verdicts: Sequence[AgentVerdict], priority: str | None) -> str:
    """Security can always block, so a high agreement never hides a security risk."""
    security_approves = any(
        v.agent == SECURITY and v.verdict == APPROVE for v in verdicts
    )
    approved = approvals(verdicts)
    if not security_approves or approved < len(AGENTS) - 1:
        return HUMAN_REVIEW
    if approved == len(AGENTS) and priority != "critical":
        return FAST_TRACK
    return LIGHT_REVIEW
