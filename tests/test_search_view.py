"""UI interaction tests for SearchView.

Feature: linxpad-review-fixes, Task 17.2
**Validates: Requirements 13.2**
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from linxpad.ui.components import (
    FileRow,
    SearchRow,
    SectionHeader,
    WebResultRow,
    WebSearchRow,
)  # noqa: E402
from linxpad.ui.theme import ROW_NORMAL, ROW_SELECTED  # noqa: E402
from linxpad.ui.views import search_view as sv  # noqa: E402
from linxpad.ui.views.search_view import SearchView  # noqa: E402

APPS = [
    {"id": "firefox", "name": "Firefox", "exec": "firefox", "comment": "Browser", "icon": ""},
    {"id": "files", "name": "Files", "exec": "files", "comment": "", "icon": ""},
]
FILES = [
    {"name": "notes.txt", "path": os.path.expanduser("~/notes.txt"), "is_dir": False},
    {"name": "docs", "path": os.path.expanduser("~/docs"), "is_dir": True},
]


class FakeService:
    def __init__(self, apps=None, files=None):
        self.apps = APPS if apps is None else apps
        self.files = FILES if files is None else files
        self.queries = []

    def app_results(self, query):
        self.queries.append(query)
        return self.apps

    def file_results(self, query):
        return self.files

    @staticmethod
    def needs_web_search(query):
        return len(query) > 8


@pytest.fixture
def hidden():
    return []


@pytest.fixture
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(sv, "spawn_detached", lambda cmd: calls.append(cmd))
    return calls


def _make(qapp, hidden, service=None, web_enabled=True):
    svc = service or FakeService()
    v = SearchView(svc, None, lambda: hidden.append(1), web_search_enabled=web_enabled)
    ctl = v._files

    def _fake_search(query):
        ctl._active_id = ctl._next_id = ctl._next_id + 1
        for item in svc.file_results(query):
            ctl.on_result(ctl._active_id, item)

    ctl.search = _fake_search
    return v


@pytest.fixture
def view(qapp, hidden):
    v = _make(qapp, hidden)
    yield v
    v.cancel_web_search()


def _headers(view):
    return [
        view._vbox.itemAt(i).widget()
        for i in range(view._vbox.count() - 1)
        if isinstance(view._vbox.itemAt(i).widget(), SectionHeader)
    ]


def _header_texts(view):
    return [h._label.text() for h in _headers(view)]


# ── search input handling ────────────────────────────────────────────────────


def test_short_query_renders_apps_and_files(view):
    view.set_query("fi")
    kinds = [type(r) for r in view.rows]
    assert kinds == [SearchRow, SearchRow, FileRow, FileRow]
    assert _header_texts(view) == ["APPLICATIONS", "FILE SYSTEM"]
    assert view.selected == 0


def test_long_query_adds_web_search_row_and_header(view):
    view.set_query("long query text")
    assert isinstance(view.rows[-1], WebSearchRow)
    assert "WEB SEARCH" in _header_texts(view)
    assert view._web_header is not None
    assert "searching" in view._web_header._label.text()


def test_query_of_exactly_eight_chars_has_no_web_row(view):
    view.set_query("12345678")
    assert not any(isinstance(r, WebSearchRow) for r in view.rows)
    assert view._web_header is None


def test_only_apps_omits_file_section(qapp, hidden):
    v = _make(qapp, hidden, FakeService(files=[]))
    v.set_query("fi")
    assert _header_texts(v) == ["APPLICATIONS"]
    assert len(v.rows) == 2


def test_only_files_omits_app_section(qapp, hidden):
    v = _make(qapp, hidden, FakeService(apps=[]))
    v.set_query("no")
    assert _header_texts(v) == ["FILE SYSTEM"]
    assert all(isinstance(r, FileRow) for r in v.rows)


def test_no_results_short_query_renders_nothing(qapp, hidden):
    v = _make(qapp, hidden, FakeService(apps=[], files=[]))
    v.set_query("zz")
    assert v.rows == []
    assert _header_texts(v) == []


# ── result display updates ───────────────────────────────────────────────────


def test_new_query_replaces_previous_results(qapp, hidden):
    svc = FakeService()
    v = _make(qapp, hidden, svc)
    v.set_query("fi")
    assert len(v.rows) == 4
    svc.apps, svc.files = APPS[:1], []
    v.set_query("fir")
    assert len(v.rows) == 1
    assert svc.queries == ["fi", "fir"]


def test_apply_web_results_adds_rows_and_updates_header(view):
    view.set_query("long query text")
    before = len(view.rows)
    view._apply_web_results(
        [
            {"title": "A", "url": "https://a.example/x", "description": "d"},
            {"title": "B", "url": "https://b.example/y", "base": "b.example"},
        ]
    )
    assert len(view.rows) == before + 2
    assert all(isinstance(r, WebResultRow) for r in view.rows[-2:])
    assert view._web_header._label.text() == "WEB RESULTS  ·  2 found"


def test_apply_web_results_empty_sets_no_results(view):
    view.set_query("long query text")
    before = len(view.rows)
    view._apply_web_results([])
    assert len(view.rows) == before
    assert view._web_header._label.text() == "WEB RESULTS  ·  no results"


def test_apply_web_results_without_header_is_noop(view):
    view.set_query("fi")
    before = len(view.rows)
    view._apply_web_results([{"title": "A", "url": "https://a.example"}])
    assert len(view.rows) == before


def test_highlight_updates_styles_and_selected(view):
    view.set_query("fi")
    view.highlight(2)
    assert view.selected == 2
    assert [r.styleSheet() for r in view.rows] == [
        ROW_NORMAL,
        ROW_NORMAL,
        ROW_SELECTED,
        ROW_NORMAL,
    ]


def test_highlight_out_of_range_keeps_no_row_selected(view):
    view.set_query("fi")
    view.highlight(99)
    assert view.selected == 99
    assert all(r.styleSheet() == ROW_NORMAL for r in view.rows)


# ── view switching: filesystem vs web results ────────────────────────────────


def test_switching_from_long_to_short_query_drops_web_content(view):
    view.set_query("long query text")
    view._apply_web_results([{"title": "A", "url": "https://a.example"}])
    view.set_query("fi")
    assert not any(isinstance(r, (WebSearchRow, WebResultRow)) for r in view.rows)
    assert _header_texts(view) == ["APPLICATIONS", "FILE SYSTEM"]
    assert view._web_header is None


def test_switching_from_short_to_long_query_adds_web_section(view):
    view.set_query("fi")
    view.set_query("something longer")
    assert isinstance(view.rows[-1], WebSearchRow)
    assert _header_texts(view)[-1].startswith("WEB RESULTS")


def test_late_web_results_after_switch_to_short_query_ignored(view):
    view.set_query("long query text")
    view.set_query("fi")
    view._apply_web_results([{"title": "A", "url": "https://a.example"}])
    assert not any(isinstance(r, WebResultRow) for r in view.rows)


def test_web_search_not_started_for_short_query(qapp, hidden, monkeypatch):
    v = _make(qapp, hidden)
    started = []
    monkeypatch.setattr(v._web, "search", lambda q: started.append(q))
    v.set_query("fi")
    v.set_query("long query text")
    assert started == ["long query text"]


# ── clear search ─────────────────────────────────────────────────────────────


def test_empty_query_with_no_results_clears_view(qapp, hidden):
    svc = FakeService()
    v = _make(qapp, hidden, svc)
    v.set_query("fi")
    svc.apps, svc.files = [], []
    v.set_query("")
    assert v.rows == []
    assert v.selected == 0
    assert v._vbox.count() == 1  # only the trailing stretch remains


def test_clear_resets_state(view):
    view.set_query("long query text")
    view.highlight(1)
    view._clear()
    assert view.rows == []
    assert view.selected == 0
    assert view._web_header is None
    assert view._vbox.count() == 1


def test_set_query_cancels_pending_web_search(view, monkeypatch):
    cancelled = []
    monkeypatch.setattr(view._web, "cancel", lambda: cancelled.append(1))
    view.set_query("fi")
    assert cancelled == [1]


def test_cancel_web_search_delegates(view, monkeypatch):
    cancelled = []
    monkeypatch.setattr(view._web, "cancel", lambda: cancelled.append(1))
    view.cancel_web_search()
    assert cancelled == [1]


# ── actions ──────────────────────────────────────────────────────────────────


def test_launch_first_with_no_rows_is_noop(qapp, hidden):
    v = _make(qapp, hidden, FakeService(apps=[], files=[]))
    v.set_query("zz")
    v.launch_first()
    assert hidden == []


def test_launch_first_launches_app_and_hides(view, hidden, monkeypatch):
    launched = []
    monkeypatch.setattr(
        sv.ApplicationLauncher, "launch", lambda cmd: (launched.append(cmd) or (True, ""))
    )
    view.set_query("fi")
    view.launch_first()
    assert launched == ["firefox"]
    assert hidden == [1]


def test_launch_failure_shows_warning_and_does_not_hide(view, hidden, monkeypatch):
    warnings = []
    monkeypatch.setattr(sv.ApplicationLauncher, "launch", lambda cmd: (False, "boom"))
    monkeypatch.setattr(sv.QMessageBox, "warning", lambda *a: warnings.append(a[1:]))
    view.set_query("fi")
    view.launch_first()
    assert warnings == [("Launch Failed", "boom")]
    assert hidden == []


def test_file_row_click_opens_path_and_hides(view, hidden, opened):
    view.set_query("fi")
    view.rows[2]._on_click()
    assert opened == [["xdg-open", FILES[0]["path"]]]
    assert hidden == [1]


def test_web_search_row_click_opens_quoted_provider_url(view, hidden, opened):
    view.set_query("a b c d e f g h i")
    view.rows[-1]._on_click()
    assert opened == [["xdg-open", "https://duckduckgo.com/?q=a+b+c+d+e+f+g+h+i"]]
    assert hidden == [1]


def test_web_result_row_click_opens_url(view, hidden, opened):
    view.set_query("long query text")
    view._apply_web_results([{"title": "A", "url": "https://a.example/x"}])
    view.rows[-1]._on_click()
    assert opened == [["xdg-open", "https://a.example/x"]]
    assert hidden == [1]


# ── web search toggle (privacy) ──────────────────────────────────────────────


@pytest.mark.parametrize("query", ["long query text", "12345678"])
def test_toggle_off_shows_no_web_row_or_section(qapp, hidden, query):
    v = _make(qapp, hidden, web_enabled=False)
    v.set_query(query)
    assert not any(isinstance(r, WebSearchRow) for r in v.rows)
    assert not any(t.startswith("WEB") for t in _header_texts(v))
    assert v._web_header is None


def test_toggle_off_removes_existing_web_row_on_next_render(qapp, hidden):
    state = {"on": True}
    v = _make(qapp, hidden)
    v._web_search_enabled = lambda: state["on"]
    v.set_query("long query text")
    assert any(isinstance(r, WebSearchRow) for r in v.rows)
    state["on"] = False
    v.set_query("long query text")
    assert not any(isinstance(r, WebSearchRow) for r in v.rows)
    assert not any(t.startswith("WEB") for t in _header_texts(v))
    v.cancel_web_search()


def test_search_result_launches_with_its_id_not_exec(qapp, hidden, monkeypatch):
    apps = [{"id": "org.x.App.desktop", "name": "Xapp", "exec": "x --flag %U", "icon": ""}]
    v = _make(qapp, hidden, FakeService(apps=apps, files=[]))
    launched = []
    monkeypatch.setattr(
        sv.ApplicationLauncher, "launch", lambda cmd: (launched.append(cmd) or (True, ""))
    )
    v.set_query("xa")
    v.launch_first()
    assert launched == ["org.x.App.desktop"]
    v.cancel_web_search()


def test_web_result_non_web_url_not_opened(view, hidden, opened):
    view.set_query("long query text")
    view._make_url_opener("file:///etc/passwd")()
    assert opened == []
    assert hidden == []


# --- task 8.11: plain text and provider on search rows (Req 10.1, 13.2) ---
def test_search_rows_use_plain_text_format(qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QLabel

    for row in (
        FileRow({"name": "<b>x</b>", "path": "/tmp/<i>y", "is_dir": False}, lambda: None),
        WebSearchRow("<b>q</b>", lambda: None),
    ):
        labels = row.findChildren(QLabel)
        assert labels
        for lb in labels:
            if lb.text() and lb is not row.icon_label:
                assert lb.textFormat() == Qt.TextFormat.PlainText


def test_web_search_row_shows_provider_url(qapp):
    from PyQt6.QtWidgets import QLabel

    row = WebSearchRow("a b", lambda: None)
    texts = [lb.text() for lb in row.findChildren(QLabel)]
    assert "https://duckduckgo.com/?q=a+b" in texts
