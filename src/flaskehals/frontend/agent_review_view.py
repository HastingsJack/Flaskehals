"""Streamlit parts of the AI review agents (features/dashboard/ai-review-agents.feature)."""

from collections.abc import Callable, Sequence

import streamlit as st

from flaskehals.domain.bottlenecks import WaitingPullRequest
from flaskehals.domain.errors import DataStoreError
from flaskehals.domain.review_agents import (
    AGENTS,
    FAST_TRACK,
    HUMAN_REVIEW,
    LIGHT_REVIEW,
    AgentVerdict,
    approvals,
    format_agreement,
    review_level,
)
from flaskehals.services.agent_review import OnProgress

MESSAGE_KEY = "agent_review_message"
BUTTON_HELP = "Five AI agents review the diff from GitHub, each with its own focus."
NO_REAL_PULL_REQUESTS = "No waiting pull requests from GitHub to review."
_AGENT_ORDER = {agent.name: position for position, agent in enumerate(AGENTS)}

# Soft background with dark text, so the cell stays readable; the text itself
# still says what the colour means.
GREEN = "background-color: #DCFCE7; color: #166534"
AMBER = "background-color: #FEF3C7; color: #92400E"
RED = "background-color: #FEE2E2; color: #991B1B"
_LEVEL_COLOURS = {FAST_TRACK: GREEN, LIGHT_REVIEW: AMBER, HUMAN_REVIEW: RED}

RunAgents = Callable[[int, str, OnProgress], tuple[AgentVerdict, ...]]


def agent_columns(pr: WaitingPullRequest) -> dict[str, str]:
    if not pr.agent_verdicts:
        return {"Agents": "", "Review level": ""}
    return {
        "Agents": format_agreement(pr.agent_verdicts),
        "Review level": review_level(pr.agent_verdicts, pr.priority),
    }


def agent_cell_styles(pr: WaitingPullRequest) -> dict[str, str]:
    """CSS for the agent columns: all approve is green, one short amber, else red."""
    if not pr.agent_verdicts:
        return {"Agents": "", "Review level": ""}
    missing = len(AGENTS) - approvals(pr.agent_verdicts)
    return {
        "Agents": GREEN if missing == 0 else AMBER if missing == 1 else RED,
        "Review level": _LEVEL_COLOURS[review_level(pr.agent_verdicts, pr.priority)],
    }


def render_agent_review(
    waiting: Sequence[WaitingPullRequest],
    run: RunAgents,
    missing_settings: Sequence[str],
) -> None:
    _run_button(waiting, run, missing_settings)
    reviewed = [pr for pr in waiting if pr.agent_verdicts]
    if reviewed:
        with st.expander("Agent details"):
            for pr in reviewed:
                _details(pr)


def _run_button(
    waiting: Sequence[WaitingPullRequest],
    run: RunAgents,
    missing_settings: Sequence[str],
) -> None:
    message = st.session_state.pop(MESSAGE_KEY, None)
    real = [pr for pr in waiting if not pr.seeded]
    picker, button = st.columns([3, 1], vertical_alignment="bottom")
    chosen = picker.selectbox(
        "Pull request for the agents",
        real,
        format_func=lambda pr: f"#{pr.number} {pr.title}",
        placeholder=NO_REAL_PULL_REQUESTS,
    )
    if missing_settings:
        help_text = f"Needs {', '.join(missing_settings)}."
    elif not real:
        help_text = NO_REAL_PULL_REQUESTS
    else:
        help_text = BUTTON_HELP
    pressed = button.button(
        "Run agents", disabled=bool(missing_settings) or not real, help=help_text
    )
    if pressed and chosen is not None and not missing_settings:
        try:
            with st.status("The agents are reviewing...") as status:
                verdicts = run(
                    chosen.number,
                    chosen.title,
                    lambda agent: status.write(f"{agent.name} agent is reviewing..."),
                )
        except DataStoreError as exc:
            st.error(str(exc))
            return
        # Kept over the reload, so the table is drawn from the stored results first.
        st.session_state[MESSAGE_KEY] = (
            f"#{chosen.number}: {format_agreement(verdicts)}."
        )
        st.rerun()
    if message:
        st.success(message)


def _details(pr: WaitingPullRequest) -> None:
    columns = agent_columns(pr)
    st.markdown(
        f"**#{pr.number} {pr.title}** · {columns['Agents']} · {columns['Review level']}"
    )
    verdicts = sorted(pr.agent_verdicts, key=lambda v: _AGENT_ORDER.get(v.agent, 99))
    st.dataframe(
        [
            {"Agent": v.agent, "Verdict": v.verdict, "Reason": v.reason}
            for v in verdicts
        ],
        hide_index=True,
    )
