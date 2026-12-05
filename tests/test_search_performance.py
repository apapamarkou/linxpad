"""Performance tests for search responsiveness (task 19.7).

**Validates: Requirements 3.1, 3.6, 13.8**
Network is mocked via ``linxpad.services.websearch.urlopen``.
"""

import io
import os
import tempfile
import threading
import time
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QCoreApplication

from linxpad.services.filesearch import FilesearchController
from linxpad.ui.services.search_service import WebSearchController

_app = QCoreApplication.instance() or QCoreApplication([])

FS_SEARCH_BUDGET_S = 2.0
MAX_EVENT_LOOP_GAP_S = 0.15
DEBOUNCE_S = 1.5
DEBOUNCE_TOLERANCE_S = 0.25


def _pump_until(predicate, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _app.processEvents()
        if predicate():
            return True
        time.sleep(0.001)
    return predicate()


def _make_tree(root: str, dirs=40, files=50) -> None:
    for d in range(dirs):
        sub = os.path.join(root, f"dir{d}")
        os.makedirs(sub)
        for f in range(files):
            open(os.path.join(sub, f"file{f}.txt"), "w").close()
    open(os.path.join(root, "needle_target.txt"), "w").close()


def _fake_urlopen(called_at: list):
    def _open(req, timeout=None):
        called_at.append((time.monotonic(), threading.current_thread()))
        resp = MagicMock()
        resp.__enter__.return_value = io.BytesIO(b"<html></html>")
        resp.__exit__.return_value = False
        return resp

    return _open


def test_filesearch_completes_within_budget():
    with tempfile.TemporaryDirectory() as root:
        _make_tree(root)
        results, finished = [], []
        c = FilesearchController(max_results=50, root=root)
        c.on_result = lambda qid, r: results.append(r)
        c.on_finished = lambda qid: finished.append(qid)
        start = time.monotonic()
        c.search("needle")
        assert _pump_until(lambda: bool(finished))
        elapsed = time.monotonic() - start
        c.cancel()
    assert [r["name"] for r in results] == ["needle_target.txt"]
    assert elapsed < FS_SEARCH_BUDGET_S, f"search took {elapsed:.3f}s"


def test_filesearch_runs_off_ui_thread_and_ui_stays_responsive():
    with tempfile.TemporaryDirectory() as root:
        _make_tree(root, dirs=80, files=100)
        finished = []
        c = FilesearchController(max_results=50, root=root)
        c.on_finished = lambda qid: finished.append(qid)
        worker_threads = []
        orig_walk = os.walk

        def spy_walk(*a, **kw):
            worker_threads.append(threading.current_thread())
            return orig_walk(*a, **kw)

        with patch("linxpad.services.filesearch.os.walk", spy_walk):
            c.search("no_such_name")
            gaps, last = [], time.monotonic()
            deadline = last + 10
            while not finished and time.monotonic() < deadline:
                _app.processEvents()
                now = time.monotonic()
                gaps.append(now - last)
                last = now
                time.sleep(0.005)
        c.cancel()
    assert finished, "search did not finish"
    assert worker_threads and all(t is not threading.main_thread() for t in worker_threads)
    assert len(gaps) > 1
    assert max(gaps) < MAX_EVENT_LOOP_GAP_S, f"event loop blocked {max(gaps):.3f}s"


def test_search_call_returns_quickly_on_large_tree():
    with tempfile.TemporaryDirectory() as root:
        _make_tree(root, dirs=80, files=100)
        c = FilesearchController(max_results=50, root=root)
        start = time.monotonic()
        c.search("zzz_none")
        call_time = time.monotonic() - start
        c.cancel()
    assert call_time < 0.1, f"search() blocked caller for {call_time:.3f}s"


def test_web_search_debounce_fires_at_1_5s_off_ui_thread():
    called = []
    with patch("linxpad.services.websearch.urlopen", _fake_urlopen(called)):
        c = WebSearchController(lambda r: None, web_search_enabled=True)
        assert c.DELAY_MS == 1500
        start = time.monotonic()
        c.search("a long enough query")
        assert _pump_until(lambda: bool(called), timeout=4)
        w = c._worker
        if w is not None:
            w.wait(2000)
        c.cancel()
    elapsed = called[0][0] - start
    assert abs(elapsed - DEBOUNCE_S) < DEBOUNCE_TOLERANCE_S, f"fired after {elapsed:.3f}s"
    assert called[0][1] is not threading.main_thread()


def test_web_search_debounce_resets_on_rapid_typing():
    called = []
    with patch("linxpad.services.websearch.urlopen", _fake_urlopen(called)):
        c = WebSearchController(lambda r: None, web_search_enabled=True)
        start = time.monotonic()
        for q in ("typing query 1", "typing query 12", "typing query 123"):
            c.search(q)
            last_input = time.monotonic()
            _pump_until(lambda: False, timeout=0.5)
        assert _pump_until(lambda: bool(called), timeout=4)
        w = c._worker
        if w is not None:
            w.wait(2000)
        c.cancel()
    assert len(called) == 1, "only one request expected after debounce"
    assert abs((called[0][0] - last_input) - DEBOUNCE_S) < DEBOUNCE_TOLERANCE_S
    assert called[0][0] - start > 1.5 + 0.9


def test_web_search_not_triggered_for_short_query_or_privacy_off():
    called = []
    with patch("linxpad.services.websearch.urlopen", _fake_urlopen(called)):
        short = WebSearchController(lambda r: None, web_search_enabled=True)
        short.search("12345678")  # exactly 8 chars: not > 8
        off = WebSearchController(lambda r: None, web_search_enabled=False)
        off.search("a long enough query")
        _pump_until(lambda: False, timeout=1.8)
        short.cancel()
        off.cancel()
    assert called == []
