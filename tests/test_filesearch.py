"""Property tests for search result validation.
Feature: linxpad-review-fixes, Property 3.9: Search Result Validation
**Validates: Requirements 3.9**
Late-arriving results for cancelled queries must be discarded.
"""

import os
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st
from PyQt6.QtCore import QCoreApplication

from linxpad.services.filesearch import FilesearchController

_app = QCoreApplication.instance()

_query = st.text(alphabet="abcdef", min_size=1, max_size=6)
_SETTINGS = dict(deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])


def _make_tree(queries, per_query: int = 5) -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    for q in queries:
        for i in range(per_query):
            open(os.path.join(tmp.name, f"{q}_{i}"), "w").close()
    return tmp


def _pump(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _app.processEvents()
        if predicate():
            return True
        time.sleep(0.002)
    _app.processEvents()
    return predicate()


@settings(max_examples=20, **_SETTINGS)
@given(q1=_query, q2=_query)
def test_late_results_discarded_for_cancelled_query(q1, q2):
    """Validates: Requirement 3.9"""
    assume(q1 != q2)
    results, finished = [], []
    with _make_tree([q1, q2]) as root:
        controller = FilesearchController(max_results=100, root=root)
        controller.on_result = lambda qid, r: results.append((qid, r))
        controller.on_finished = lambda qid: finished.append(qid)
        controller.search(q1)
        first_id = controller.current_id
        controller.search(q2)
        second_id = controller.current_id
        assert second_id != first_id
        assert _pump(lambda: second_id in finished)
        controller.cancel()
    assert len(results) > 0, "Second query delivered no results"
    assert all(qid == second_id for qid, _ in results), "Query A results leaked through"
    assert all(q2 in r["name"] for _, r in results), "Incorrect query results"
    assert first_id not in finished, "Cancelled query should not finish"


@settings(max_examples=15, **_SETTINGS)
@given(query=_query)
def test_concurrent_searches_isolated(query):
    """Validates: Requirement 3.9"""
    results, finished = [], []
    new_query = f"{query}_new"
    with _make_tree([query, new_query]) as root:
        controller = FilesearchController(max_results=100, root=root)
        controller.on_result = lambda qid, r: results.append((qid, r))
        controller.on_finished = lambda qid: finished.append(qid)
        controller.search(query)
        first_id = controller.current_id
        controller.search(new_query)
        second_id = controller.current_id
        assert second_id != first_id
        assert _pump(lambda: second_id in finished)
        controller.cancel()
    assert len(results) > 0, "Second query should have results"
    assert all(qid == second_id for qid, _ in results)
    assert all(new_query in r["name"] for _, r in results)


@settings(max_examples=10, **_SETTINGS)
@given(q1=_query, q2=_query, q3=_query)
def test_multiple_query_cancellations(q1, q2, q3):
    """Validates: Requirement 3.9"""
    assume(len({q1, q2, q3}) == 3)
    results, finished = [], []
    with _make_tree([q1, q2, q3]) as root:
        controller = FilesearchController(max_results=100, root=root)
        controller.on_result = lambda qid, r: results.append((qid, r))
        controller.on_finished = lambda qid: finished.append(qid)
        controller.search(q1)
        first_id = controller.current_id
        controller.search(q2)
        second_id = controller.current_id
        controller.search(q3)
        third_id = controller.current_id
        assert len({first_id, second_id, third_id}) == 3
        assert _pump(lambda: third_id in finished)
        controller.cancel()
    assert len(results) > 0, "Third query should have results"
    assert all(qid == third_id for qid, _ in results), "Only third query results allowed"
    assert first_id not in finished and second_id not in finished
