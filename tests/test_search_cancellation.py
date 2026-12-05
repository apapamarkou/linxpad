"""Property test for search cancellation.

Feature: linxpad-review-fixes, Property 6: Search Cancellation
**Validates: Requirements 3.2, 3.3**
"""

import os
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st
from PyQt6.QtCore import QCoreApplication

from linxpad.services.filesearch import FilesearchController

_app = QCoreApplication.instance()

SLOW_ITEMS = 2000
SLOW_DELAY = 0.005  # first walk would take ~10s if never cancelled
FAST_ITEMS = 5


def _fake_walk(root, *args, **kwargs):
    """Root encodes ``<kind>:<query>``; names always contain the query."""
    kind, query = root.split(":", 1)
    if kind == "slow":
        for i in range(SLOW_ITEMS):
            time.sleep(SLOW_DELAY)
            yield root, [], [f"{query}_{i}"]
    else:
        for i in range(FAST_ITEMS):
            yield root, [], [f"{query}_{i}"]


def _pump(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _app.processEvents()
        if predicate():
            return True
        time.sleep(0.002)
    _app.processEvents()
    return predicate()


_query = st.text(alphabet="abcdef", min_size=1, max_size=6)


@settings(
    max_examples=15,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(q1=_query, q2=_query)
def test_new_query_cancels_previous_search(q1, q2):
    """Property 6: a new query cancels the running search; only the new
    query's results are delivered afterwards."""
    assume(q1 != q2)
    results = []  # (query_id, result)
    finished = []

    with patch("linxpad.services.filesearch.os.walk", _fake_walk):
        controller = FilesearchController(max_results=10_000, root=f"slow:{q1}")
        controller.on_result = lambda qid, r: results.append((qid, r))
        controller.on_finished = lambda qid: finished.append(qid)

        controller.search(q1)
        first_id = controller.current_id
        first_worker = controller._worker
        assert _pump(lambda: any(qid == first_id for qid, _ in results))
        assert first_worker.isRunning()

        # Submit a new query before the first search can complete.
        controller._root = f"fast:{q2}"
        controller.search(q2)
        second_id = controller.current_id
        second_worker = controller._worker

        # First search was cancelled and stopped without finishing.
        assert second_id != first_id
        assert first_worker.isFinished()
        assert not first_worker.isRunning()

        # Discard anything emitted by the first worker before cancellation.
        _app.processEvents()
        results.clear()
        finished.clear()

        assert second_worker.wait(5000)
        assert _pump(lambda: second_id in finished)
        _app.processEvents()
        controller.cancel()

    assert first_id not in finished
    assert results, "second query delivered no results"
    assert all(qid == second_id for qid, _ in results)
    assert all(q2 in r["name"] for _, r in results)
    assert len(results) == FAST_ITEMS
    assert controller.is_current(q2) is False  # cancel() cleared the query
