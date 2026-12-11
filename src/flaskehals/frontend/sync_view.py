"""Streamlit "Sync now" button."""

from collections.abc import Callable

import streamlit as st

from flaskehals.domain.errors import DataStoreError
from flaskehals.services.sync import SyncResult

MESSAGE_KEY = "sync_message"
NOT_CONFIGURED_HELP = "Needs GITHUB_TOKEN and GITHUB_REPOSITORY."
BUTTON_HELP = "Read pull requests and comments from GitHub into Neo4j."

SyncRunner = Callable[[], SyncResult]


def render_sync_button(run_sync: SyncRunner | None) -> None:
    message = st.session_state.pop(MESSAGE_KEY, None)
    pressed = st.button(
        "Sync now",
        disabled=run_sync is None,
        help=BUTTON_HELP if run_sync else NOT_CONFIGURED_HELP,
    )
    if pressed and run_sync is not None:
        try:
            with st.spinner("Syncing with GitHub..."):
                result = run_sync()
        except DataStoreError as exc:
            st.error(str(exc))
            return
        # Kept over the reload, so the tables are drawn from the new data first.
        st.session_state[MESSAGE_KEY] = (
            f"Synced {result.pull_requests} pull requests and "
            f"{result.comments} comments from GitHub."
        )
        st.rerun()
    if message:
        st.success(message)
