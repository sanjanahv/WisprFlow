"""Test isolation for Windows SQLite handles and project-local temp storage."""

import time

import pytest


@pytest.fixture(autouse=True)
def release_flowfiles_sessions():
    yield
    # The application deliberately keeps session state in memory.  Clear it
    # between tests so background indexing threads and SQLite handles from a
    # prior tmp_path cannot lock the next test's cleanup on Windows.
    try:
        from app import main

        main.SESSIONS.clear()
    finally:
        time.sleep(0.15)
