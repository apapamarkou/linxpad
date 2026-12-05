"""Property test for stale filesystem result discarding.

Feature: linxpad-packaging-hardening, Property 2: A filesystem search result is
only delivered for the currently active query.
**Validates: Requirements 1.4**
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.services.filesearch import FilesearchController


class _NoThreadController(FilesearchController):
    """Real id bookkeeping from search()/cancel(), without spawning workers."""

    def _start_search(self, query):
        self._next_id += 1
        self._active_id = self._next_id
        return None


_ops = st.one_of(
    st.tuples(st.just("search"), st.text(max_size=8)),
    st.tuples(st.just("cancel"), st.just(0)),
    st.tuples(st.just("deliver"), st.integers(min_value=0, max_value=30)),
)


@settings(max_examples=100, deadline=None)
@given(ops=st.lists(_ops, max_size=40))
def test_only_current_query_results_reach_on_result(ops):
    """Property 2: results reach on_result only if tagged with the active id."""
    c = _NoThreadController()
    delivered = []
    c.on_result = lambda qid, r: delivered.append((qid, r))

    expected = []
    issued = 0
    active = None  # independent model of the active query id
    for n, (op, arg) in enumerate(ops):
        if op == "search":
            c.search(arg)
            issued += 1
            active = issued
        elif op == "cancel":
            c.cancel()
            active = None
        else:
            if arg == active:
                expected.append((arg, {"n": n}))
            c._handle_result(arg, {"n": n})

    assert delivered == expected


# ── Example tests: SearchView cancel-before-new-search and non-blocking return ──
# Validates: Requirements 1.2, 1.5

import threading  # noqa: E402
import time  # noqa: E402

import pytest  # noqa: E402
from PyQt6.QtCore import QThread, pyqtSignal  # noqa: E402

from linxpad.services import filesearch as fs_mod  # noqa: E402
from linxpad.ui.views.search_view import SearchView  # noqa: E402


class _FakeService:
    def app_results(self, query):
        return []

    @staticmethod
    def needs_web_search(query):
        return False


def _make_blocking_worker(events, release_all):
    class BlockingWorker(QThread):
        result_found = pyqtSignal(int, dict)
        search_finished = pyqtSignal(int)

        def __init__(self, query, query_id, max_results=50, root=None, parent=None):
            super().__init__(parent)
            self.query = query
            self._released = threading.Event()
            events.append(("created", query))

        def cancel(self):
            events.append(("cancelled", self.query))
            self._released.set()

        def run(self):  # simulates a slow os.walk until cancelled/released
            while not (self._released.is_set() or release_all.is_set()):
                if self.isInterruptionRequested():
                    break
                time.sleep(0.005)

    return BlockingWorker


@pytest.fixture
def blocking(monkeypatch, qapp):
    events = []
    release_all = threading.Event()
    monkeypatch.setattr(fs_mod, "FilesearchWorker", _make_blocking_worker(events, release_all))
    view = SearchView(_FakeService(), lambda *_: None, lambda: None)
    yield view, events
    release_all.set()
    view.cancel_file_search()


def test_second_set_query_cancels_first_worker_before_starting_new(blocking):
    """Requirement 1.2."""
    view, events = blocking
    view.set_query("abc")
    view.set_query("abcd")
    assert events.index(("cancelled", "abc")) < events.index(("created", "abcd"))


def test_set_query_returns_while_slow_walk_still_running(blocking):
    """Requirement 1.5."""
    view, events = blocking
    start = time.monotonic()
    view.set_query("abc")
    elapsed = time.monotonic() - start
    worker = view._files._worker
    assert worker is not None and worker.isRunning()
    assert elapsed < 2
