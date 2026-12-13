"""Orchestration tests for SearchService and WebSearchController."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.ui.services import search_service as ss
from linxpad.ui.services.search_service import SearchService, WebSearchController


class FakeApp:
    def __init__(self, name, comment=None):
        self.name = name
        self.comment = comment

    def to_dict(self):
        return {"name": self.name, "comment": self.comment}


def make_service(apps):
    return SearchService(SimpleNamespace(apps={a.name: a for a in apps}))


class FakeWorker:
    instances = []

    def __init__(self, query):
        self.query = query
        self.running = False
        self.quit = MagicMock()
        self.requestInterruption = MagicMock()
        self.deleteLater = MagicMock()
        self.results_ready = MagicMock()
        self.search_done = MagicMock()
        self.finished = MagicMock()
        FakeWorker.instances.append(self)

    def start(self):
        self.running = True

    def isRunning(self):
        return self.running


@pytest.fixture
def fake_worker():
    FakeWorker.instances = []
    with patch.object(ss, "WebSearchWorker", FakeWorker):
        yield FakeWorker


@pytest.fixture
def ctrl(qapp):
    c = WebSearchController(MagicMock(), web_search_enabled=True)
    yield c
    c._timer.stop()
    c._thread_timeout_timer.stop()


# --- routing -------------------------------------------------------------


def test_app_results_match_name_and_comment_sorted():
    svc = make_service(
        [FakeApp("Zed", "editor"), FakeApp("alpha", None), FakeApp("Beta", "an editor")]
    )
    res = svc.app_results("editor")
    assert [r["name"] for r in res] == ["Beta", "Zed"]
    assert all(r["type"] == "app" for r in res)
    assert svc.app_results("alp")[0]["name"] == "alpha"
    assert svc.app_results("nomatch") == []


def test_file_results_routes_to_search_home():
    with patch.object(ss, "search_home", return_value=iter([{"name": "a"}])) as sh:
        assert SearchService(None).file_results("foo") == [{"name": "a"}]
    sh.assert_called_once_with("foo")


@pytest.mark.parametrize("q,expected", [("", False), ("12345678", False), ("123456789", True)])
def test_needs_web_search_threshold(q, expected):
    assert SearchService.needs_web_search(q) is expected


# --- aggregation ---------------------------------------------------------


def test_aggregates_app_and_file_results():
    svc = make_service([FakeApp("firefox")])
    with patch.object(ss, "search_home", return_value=[{"name": "fire.txt", "type": "file"}]):
        combined = svc.app_results("fire") + svc.file_results("fire")
    assert [r["type"] for r in combined] == ["app", "file"]


def test_web_results_delivered_to_callback(ctrl, fake_worker):
    ctrl.search("long enough query")
    ctrl._run()
    w = fake_worker.instances[0]
    assert w.query == "long enough query"
    w.results_ready.connect.assert_called_once_with(ctrl._on_results)
    w.search_done.connect.assert_called_once_with(ctrl._cleanup_worker)
    assert ctrl._thread_timeout_timer.isActive()


# --- search / cancellation ----------------------------------------------


def test_search_starts_debounce_timer(ctrl):
    ctrl.search("long enough query")
    assert ctrl._timer.isActive()
    assert ctrl._pending == "long enough query"


def test_short_query_stops_timer(ctrl):
    ctrl.search("long enough query")
    ctrl.search("short")
    assert not ctrl._timer.isActive()


def test_cancel_stops_timers_and_quits_worker(ctrl, fake_worker):
    ctrl.search("long enough query")
    ctrl._run()
    w = fake_worker.instances[0]
    ctrl.cancel()
    assert not ctrl._timer.isActive()
    assert not ctrl._thread_timeout_timer.isActive()
    w.quit.assert_called_once()


def test_cancel_without_worker_is_safe(ctrl):
    ctrl.cancel()
    assert ctrl._worker is None


def test_run_replaces_running_worker(ctrl, fake_worker):
    ctrl._pending = "first long query"
    ctrl._run()
    first = fake_worker.instances[0]
    ctrl._pending = "second long query"
    ctrl._run()
    first.quit.assert_called_once()
    assert first in ctrl._retired
    first.deleteLater.assert_not_called()
    ctrl._retire_done(first)
    first.deleteLater.assert_called_once()
    assert first not in ctrl._retired
    assert ctrl._worker is fake_worker.instances[1]


def test_cleanup_worker_releases_reference(ctrl, fake_worker):
    ctrl._run()
    w = ctrl._worker
    ctrl._cleanup_worker()
    assert w in ctrl._retired
    ctrl._retire_done(w)
    w.deleteLater.assert_called_once()
    assert ctrl._worker is None
    assert ctrl._thread_start_time is None


def test_timeout_interrupts_and_cleans_running_worker(ctrl, fake_worker):
    ctrl._run()
    w = ctrl._worker
    ctrl._on_thread_timeout()
    w.requestInterruption.assert_called_once()
    assert ctrl._worker is None


def test_timeout_without_running_worker_noop(ctrl, fake_worker):
    ctrl._on_thread_timeout()
    ctrl._run()
    ctrl._worker.running = False
    w = ctrl._worker
    ctrl._on_thread_timeout()
    w.requestInterruption.assert_not_called()


def test_timeout_without_start_time(ctrl, fake_worker):
    ctrl._run()
    ctrl._thread_start_time = None
    w = ctrl._worker
    ctrl._on_thread_timeout()
    w.requestInterruption.assert_called_once()


# --- privacy toggle ------------------------------------------------------


def test_disabled_never_starts_timer(qapp):
    c = WebSearchController(MagicMock())
    c.search("long enough query")
    assert not c._timer.isActive()


def test_callable_toggle_is_evaluated_live(qapp, fake_worker):
    state = {"on": False}
    c = WebSearchController(MagicMock(), web_search_enabled=lambda: state["on"])
    c.search("long enough query")
    assert not c._timer.isActive()
    state["on"] = True
    c.search("long enough query")
    assert c._timer.isActive()
    state["on"] = False
    c._run()
    assert fake_worker.instances == []
    c._timer.stop()


def test_disabling_stops_pending_timer(qapp):
    state = {"on": True}
    c = WebSearchController(MagicMock(), web_search_enabled=lambda: state["on"])
    c.search("long enough query")
    state["on"] = False
    c.search("long enough query")
    assert not c._timer.isActive()


# Feature: linxpad-packaging-hardening, Property 1: web-search row visibility is exactly
# `enabled AND query length > 8`
# **Validates: Requirements 2.1, 2.2, 2.4**
@settings(max_examples=100)
@given(query=st.text(), enabled=st.booleans())
def test_show_web_search_property(query, enabled):
    assert SearchService.show_web_search(query, enabled) == (enabled and len(query) > 8)
