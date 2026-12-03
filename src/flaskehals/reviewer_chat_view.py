"""Streamlit chat under the waiting tables: ask questions and change reviewers."""

from collections.abc import Callable

import streamlit as st

from flaskehals.db import DataStoreError
from flaskehals.llm_recommendation import Complete
from flaskehals.reviewer_chat import (
    ChangeRefusedError,
    ChatData,
    InvalidAnswerError,
    ProposedChange,
    build_context,
    build_messages,
    parse_answer,
    validate_change,
)
from flaskehals.specification import OpenRouterError

MESSAGES_KEY = "reviewer_chat_messages"
PENDING_KEY = "reviewer_chat_pending"

HINT = 'Ask about the waiting pull requests, or say for example "Give 12 to Karen".'
NO_GITHUB_MESSAGE = (
    "Changing reviewers needs GITHUB_TOKEN and GITHUB_REPOSITORY. They are not set, "
    "but I can still answer questions."
)

# Called with the pull request number, the new reviewer and the reviewer the
# project manager saw. Raises DataStoreError with a message that is safe to show.
ChangeReviewer = Callable[[int, str, str], None]


def render_reviewer_chat(
    data: ChatData, complete: Complete | None, change: ChangeReviewer | None
) -> None:
    st.subheader("Reviewer chat")
    st.caption(HINT)
    messages: list[dict[str, str]] = st.session_state.setdefault(MESSAGES_KEY, [])
    for message in messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])

    pending: ProposedChange | None = st.session_state.get(PENDING_KEY)
    if pending is not None and change is not None:
        _confirmation(pending, change, messages)

    with st.container():  # inside a container the input stays under the tables
        text = st.chat_input("Ask a question or ask for a change", key="chat_input")
    if text:
        messages.append({"role": "user", "content": text})
        st.session_state.pop(PENDING_KEY, None)
        reply = _answer(text, messages[:-1], data, complete, change)
        messages.append({"role": "assistant", "content": reply})
        st.rerun()


def _answer(
    text: str,
    history: list[dict[str, str]],
    data: ChatData,
    complete: Complete | None,
    change: ChangeReviewer | None,
) -> str:
    """The assistant's reply. A valid change request also becomes the pending one."""
    if complete is None:
        return "The assistant is unavailable: OpenRouter is not configured."
    messages = build_messages(history, build_context(data, text), text)
    try:
        with st.spinner("Thinking..."):
            answer = parse_answer(complete(messages))
    except OpenRouterError as exc:
        return f"The assistant is unavailable: {exc}"
    except InvalidAnswerError as exc:
        return f"I could not use the assistant's answer ({exc}). Please try again."
    if answer.kind != "change":
        return answer.reply
    if change is None:
        return NO_GITHUB_MESSAGE
    try:
        proposed = validate_change(answer, data)
    except ChangeRefusedError as exc:
        return str(exc)
    st.session_state[PENDING_KEY] = proposed
    return (
        f"Change the reviewer of #{proposed.pr_number} from "
        f"{proposed.current or 'nobody'} to {proposed.new_reviewer}? "
        "Nothing is changed until you press Confirm."
    )


def _confirmation(
    pending: ProposedChange, change: ChangeReviewer, messages: list[dict[str, str]]
) -> None:
    confirm, cancel, _ = st.columns([1, 1, 4])
    if confirm.button("Confirm", key="chat_confirm", type="primary"):
        try:
            with st.spinner("Changing the reviewer..."):
                change(pending.pr_number, pending.new_reviewer, pending.current)
            result = (
                f"Done. {pending.new_reviewer} is now the reviewer of "
                f"#{pending.pr_number}."
            )
        except DataStoreError as exc:
            result = f"Nothing was changed. {exc}"
        _finish(messages, result)
    if cancel.button("Cancel", key="chat_cancel"):
        _finish(messages, "Cancelled. Nothing was changed.")


def _finish(messages: list[dict[str, str]], result: str) -> None:
    messages.append({"role": "assistant", "content": result})
    st.session_state.pop(PENDING_KEY, None)
    # Reload so the tables and the suggestions are calculated from the new data.
    st.rerun()
