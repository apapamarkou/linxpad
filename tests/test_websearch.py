"""Unit tests for web search: privacy, threshold, debounce, thread lifecycle, parsing.

Validates: Requirements 13.7
"""

import io
import os
import time
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QCoreApplication

from linxpad.services.websearch import WebSearchWorker, _extract_ddg_results
from linxpad.ui.services.search_service import SearchService, WebSearchController

_app = QCoreApplication.instance() or QCoreApplication([])

HTML = (
    '<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fx&rut=1">'
    "<b>Title</b> One</a>"
    '<a class="result__snippet" href="x">Snippet <b>one</b></a>'
    '<a class="result__a" href="/internal">Internal</a>'
    '<a class="result__snippet" href="x">skip</a>'
    '<a class="result__a" href="https://direct.org/p">Direct</a>'
    '<a class="result__snippet" href="x">Snip two</a>'
)


def _pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        _app.processEvents()
        time.sleep(0.005)


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


# --- parsing ---
def test_parse_unwraps_redirect_and_strips_tags():
    res = _extract_ddg_results(HTML)
    assert res[0] == {
        "title": "Title One",
        "url": "https://example.com/x",
        "base": "example.com",
        "description": "Snippet one",
    }


def test_parse_skips_internal_links_and_keeps_direct():
    res = _extract_ddg_results(HTML)
    assert [r["url"] for r in res] == ["https://example.com/x", "https://direct.org/p"]


def test_parse_max_results_and_empty():
    assert _extract_ddg_results("") == []
    assert len(_extract_ddg_results(HTML, max_results=1)) == 1


def test_parse_skips_empty_title_and_non_http():
    html = (
        '<a class="result__a" href="https://a.com"><i></i></a><a class="result__snippet">s</a>'
        '<a class="result__a" href="ftp://a.com">T</a><a class="result__snippet">s</a>'
    )
    assert _extract_ddg_results(html) == []


# --- threshold ---
@pytest.mark.parametrize("q,expected", [("12345678", False), ("123456789", True), ("", False)])
def test_needs_web_search_threshold(q, expected):
    assert SearchService.needs_web_search(q) is expected


# --- privacy / debounce ---
def test_disabled_does_not_start_timer():
    c = WebSearchController(lambda r: None, web_search_enabled=False)
    c.search("a long enough query")
    assert not c._timer.isActive()


def test_short_query_does_not_start_timer():
    c = WebSearchController(lambda r: None, web_search_enabled=True)
    c.search("short")
    assert not c._timer.isActive()


def test_enabled_long_query_starts_timer_with_1500ms():
    assert WebSearchController.DELAY_MS == 1500
    c = WebSearchController(lambda r: None, web_search_enabled=True)
    c.search("a long enough query")
    assert c._timer.isActive()
    assert c._timer.interval() == 1500
    c.cancel()
    assert not c._timer.isActive()


def test_callable_enabled_flag_and_run_respects_privacy():
    flag = {"v": True}
    c = WebSearchController(lambda r: None, web_search_enabled=lambda: flag["v"])
    c.search("a long enough query")
    flag["v"] = False
    with patch("linxpad.ui.services.search_service.WebSearchWorker") as w:
        c._run()
        w.assert_not_called()


def test_new_search_restarts_debounce_with_latest_query():
    c = WebSearchController(lambda r: None, web_search_enabled=True)
    c.search("first long query")
    c.search("second long query")
    assert c._pending == "second long query"
    c.cancel()


def test_disabling_stops_pending_timer():
    flag = {"v": True}
    c = WebSearchController(lambda r: None, web_search_enabled=lambda: flag["v"])
    c.search("a long enough query")
    flag["v"] = False
    c.search("a long enough query")
    assert not c._timer.isActive()


# --- thread lifecycle ---
def test_run_delivers_results_and_cleans_up():
    got = []
    c = WebSearchController(got.append, web_search_enabled=True)
    with patch("linxpad.services.websearch.urlopen", return_value=_Resp(HTML.encode())):
        c._pending = "a long enough query"
        c._run()
        worker = c._worker
        assert worker is not None and c._thread_timeout_timer.isActive()
        worker.wait(3000)
        _pump(0.2)
    assert got and len(got[0]) == 2
    assert c._worker is None
    assert not c._thread_timeout_timer.isActive()


def test_run_replaces_running_worker():
    c = WebSearchController(lambda r: None, web_search_enabled=True)
    old = MagicMock()
    old.isRunning.return_value = True
    c._worker = old
    with patch("linxpad.ui.services.search_service.WebSearchWorker") as w:
        c._pending = "q"
        c._run()
        old.quit.assert_called_once()
        w.return_value.start.assert_called_once()


def test_cancel_quits_running_worker():
    c = WebSearchController(lambda r: None, web_search_enabled=True)
    c._worker = MagicMock()
    c._worker.isRunning.return_value = True
    c.cancel()
    c._worker.quit.assert_called_once()


def test_thread_timeout_interrupts_and_cleans():
    c = WebSearchController(lambda r: None, web_search_enabled=True)
    w = MagicMock()
    w.isRunning.return_value = True
    c._worker = w
    c._thread_start_time = time.time()
    c._on_thread_timeout()
    w.requestInterruption.assert_called_once()
    assert c._worker is None


def test_thread_timeout_noop_without_worker():
    c = WebSearchController(lambda r: None, web_search_enabled=True)
    c._on_thread_timeout()
    c._cleanup_worker()
    assert c._worker is None


# --- worker ---
def test_worker_cancelled_before_run_makes_no_request():
    w = WebSearchWorker("q")
    fin, res = [], []
    w.finished.connect(lambda: fin.append(1))
    w.results_ready.connect(res.append)
    w.cancel()
    with patch("linxpad.services.websearch.urlopen") as u:
        w.run()
        u.assert_not_called()
    assert fin == [1] and res == []


def test_worker_error_emits_empty_results():
    w = WebSearchWorker("q")
    res = []
    w.results_ready.connect(res.append)
    with patch("linxpad.services.websearch.urlopen", side_effect=OSError("boom")):
        w.run()
    assert res == [[]]


def test_worker_error_when_cancelled_emits_nothing():
    w = WebSearchWorker("q")
    res = []
    w.results_ready.connect(res.append)

    def boom(*a, **k):
        w.cancel()
        raise OSError("x")

    with patch("linxpad.services.websearch.urlopen", side_effect=boom):
        w.run()
    assert res == []


def test_worker_cancelled_during_read():
    w = WebSearchWorker("q")
    res = []
    w.results_ready.connect(res.append)

    class R(_Resp):
        def read(self, n=-1):
            w.cancel()
            return b"data"

    with patch("linxpad.services.websearch.urlopen", return_value=R(b"")):
        w.run()
    assert res == []


def test_worker_cancelled_after_read():
    w = WebSearchWorker("q")
    res = []
    w.results_ready.connect(res.append)
    resp = _Resp(b"")

    def fake_open(*a, **k):
        w.cancel()
        return resp

    with patch("linxpad.services.websearch.urlopen", side_effect=fake_open):
        w.run()
    assert res == []
