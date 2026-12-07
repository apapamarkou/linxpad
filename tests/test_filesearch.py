"""Property tests for search result validation.
Feature: linxpad-review-fixes, Property 3.9: Search Result Validation
**Validates: Requirements 3.9**
Late-arriving results for cancelled queries must be discarded.
"""

import os
import tempfile
import threading
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st
from PyQt6.QtCore import QCoreApplication

from linxpad.services import filesearch as fs
from linxpad.services.filesearch import FilesearchController, FilesearchWorker, search_home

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


# --- Task 17.8: worker, cancellation, filtering, traversal (Requirements 13.8) ---


def _run_worker(root, query, max_results=50):
    w = FilesearchWorker(query, 7, max_results, root)
    found, done = [], []
    w.result_found.connect(lambda qid, r: found.append((qid, r)))
    w.search_finished.connect(lambda qid: done.append(qid))
    return w, found, done


def _tree(tmp):
    os.makedirs(os.path.join(tmp, "sub", "deep"))
    os.makedirs(os.path.join(tmp, ".hidden"))
    for p in (
        "a_match.txt",
        "sub/b_match.txt",
        "sub/deep/c_match",
        ".hidden/d_match",
        ".dot_match",
        "other.txt",
    ):
        open(os.path.join(tmp, p), "w").close()


def test_worker_runs_on_background_thread_and_finishes():
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        w, found, done = _run_worker(tmp, "match")
        w.start()
        assert w.wait(5000)
        _app.processEvents()
        assert done == [7]
        assert len(found) == 3
        assert all(qid == 7 for qid, _ in found)


def test_worker_run_executes_off_main_thread():
    seen = []
    real_walk = os.walk

    def walk(path):
        seen.append(threading.get_ident())
        return real_walk(path)

    with tempfile.TemporaryDirectory() as tmp:
        w, _, _ = _run_worker(tmp, "x")
        with patch.object(fs.os, "walk", walk):
            w.start()
            assert w.wait(5000)
    assert seen and seen[0] != threading.get_ident()


def test_cancel_before_run_emits_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        w, found, done = _run_worker(tmp, "match")
        w.cancel()
        w.run()
        assert found == [] and done == []


def test_interruption_request_cancels():
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        w, found, done = _run_worker(tmp, "match")
        with patch.object(w, "isInterruptionRequested", return_value=True):
            w.run()
        assert found == [] and done == []


def test_cancel_mid_search_stops_and_suppresses_finished():
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        w, found, done = _run_worker(tmp, "match")
        w.result_found.connect(
            lambda *_: w.cancel(),
            type=__import__("PyQt6.QtCore", fromlist=["Qt"]).Qt.ConnectionType.DirectConnection,
        )
        w.run()
        assert len(found) == 1
        assert done == []


def test_max_results_limits_and_finishes():
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        w, found, done = _run_worker(tmp, "match", max_results=2)
        w.run()
        assert len(found) == 2 and done == [7]


def test_filtering_case_insensitive_hidden_excluded_and_is_dir():
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        os.makedirs(os.path.join(tmp, "MatchDir"))
        w, found, _ = _run_worker(tmp, "MATCH")
        w.run()
        names = {r["name"]: r for _, r in found}
        assert set(names) == {"a_match.txt", "b_match.txt", "c_match", "MatchDir"}
        assert names["MatchDir"]["is_dir"] is True
        assert names["a_match.txt"]["is_dir"] is False
        assert names["b_match.txt"]["path"] == os.path.join(tmp, "sub", "b_match.txt")


def test_no_matches_still_finishes():
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        w, found, done = _run_worker(tmp, "zzzz")
        w.run()
        assert found == [] and done == [7]


def test_default_root_is_home():
    assert FilesearchWorker("q", 1)._root == os.path.expanduser("~")


def test_search_home_traversal_filters_and_limits(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        monkeypatch.setattr(fs.os.path, "expanduser", lambda p: tmp)
        names = sorted(r["name"] for r in search_home("MATCH"))
        assert names == ["a_match.txt", "b_match.txt", "c_match"]
        assert len(list(search_home("match", max_results=1))) == 1


def test_controller_handlers_gate_on_active_id():
    c = FilesearchController()
    got, fin = [], []
    c.on_result = lambda q, r: got.append(q)
    c.on_finished = lambda q: fin.append(q)
    c._active_id = 3
    assert c.is_current_id(3) and not c.is_current_id(4)
    c._handle_result(3, {})
    c._handle_result(4, {})
    c._handle_finished(3)
    c._handle_finished(4)
    assert got == [3] and fin == [3]
    c.cancel()
    assert not c.is_current_id(3)


def test_controller_cancel_stops_worker():
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        c = FilesearchController(root=tmp)
        c.search("match")
        worker = c._worker_thread
        c.cancel()
        assert c._worker_thread is None
        assert not worker.isRunning()


# --- task 8.11: time budget, lock, shared matcher (Req 12.1, 12.3, 12.4) ---
def test_time_budget_stops_walk_with_patched_clock(tmp_path):
    for i in range(5):
        (tmp_path / f"f{i}.txt").write_text("x")
    ticks = iter([0.0, 1.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0])
    with patch.object(fs.time, "monotonic", lambda: next(ticks, 100.0)):
        w, found, done = _run_worker(str(tmp_path), "f")
        w.run()
    assert found == []
    assert done == [7]


def test_start_search_holds_lock_during_id_assignment():
    c = FilesearchController(root=tempfile.gettempdir())
    held = []

    class _Lock:
        def __init__(self, inner):
            self.inner = inner
            self.depth = 0

        def __enter__(self):
            self.depth += 1
            return self.inner.__enter__()

        def __exit__(self, *a):
            self.depth -= 1
            return self.inner.__exit__(*a)

    lock = _Lock(c._lock)
    c._lock = lock

    class _Probe(FilesearchWorker):
        def __init__(self, *a, **k):
            held.append((lock.depth, c._next_id, c._active_id))
            super().__init__(*a, **k)

    with patch.object(fs, "FilesearchWorker", _Probe):
        w = c._start_search("zzzqqq")
    w.wait(5000)
    # ID assigned under the lock, lock released before worker construction
    assert held == [(0, 1, 1)]
    assert c.is_current_id(1)


def test_search_home_and_worker_share_one_matcher(tmp_path, monkeypatch):
    calls = []
    real = fs.iter_matches

    def spy(*a, **k):
        calls.append(a[0])
        return real(*a, **k)

    monkeypatch.setattr(fs, "iter_matches", spy)
    (tmp_path / "match.txt").write_text("x")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert [r["name"] for r in search_home("match")] == ["match.txt"]
    w, found, _ = _run_worker(str(tmp_path), "match")
    w.run()
    assert [r["name"] for _, r in found] == ["match.txt"]
    assert calls == [str(tmp_path), str(tmp_path)]
