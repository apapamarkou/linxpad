"""Window lifecycle tests for LauncherWindow. Validates: Requirements 13.1"""

import os
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QEvent, QMimeData, QObject, QPointF, Qt, pyqtSignal
from PyQt6.QtGui import QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import QApplication

from linxpad.core.launcher_state import LauncherState
from linxpad.models import Application, Folder
from linxpad.services import DesktopScanner, IconResolver
from linxpad.services.settings import UISettings
from linxpad.ui.window import LauncherWindow


class _FakeConfig:
    def __init__(self, apps, folders):
        self._apps, self._folders = apps, folders

    def load(self):
        return self._apps, self._folders

    def save(self, apps, folders):
        self._apps, self._folders = apps, folders
        return True

    def is_empty(self):
        return not self._apps and not self._folders


class _StubWorker(QObject):
    results_ready = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.scan_requests = 0

    def start(self):
        pass

    def isRunning(self):
        return False

    def request_scan(self):
        self.scan_requests += 1


def _build(tmp_path, keep, extra=""):
    apps = {
        "a1": Application(id="a1", name="Alpha", exec="a1.desktop", sort_id=0, folder_id="f1"),
        "a2": Application(id="a2", name="Beta", exec="a2.desktop", sort_id=1, folder_id="f1"),
        "a3": Application(id="a3", name="Gamma", exec="a3.desktop", sort_id=2),
        "a4": Application(id="a4", name="Delta", exec="a4.desktop", sort_id=4),
    }
    folders = {"f1": Folder(id="f1", name="Folder", app_ids=["a1", "a2"], sort_id=3)}
    state = LauncherState(
        _FakeConfig(apps, folders), DesktopScanner(IconResolver()), IconResolver()
    )
    state.load()
    path = str(tmp_path / "settings.conf")
    with open(path, "w") as f:
        f.write(f"keep-previous-state={'yes' if keep else 'no'}\n{extra}")
    worker = _StubWorker()
    w = LauncherWindow(state, worker, UISettings(path))
    # Keep real file-search threads off the real ~ so they finish before teardown.
    w._search_view._files._root = str(tmp_path)
    return w, worker


@pytest.fixture
def win(tmp_path, qapp):
    w, _ = _build(tmp_path, keep=False)
    yield w
    w.close()


@pytest.fixture
def win_keep(tmp_path, qapp):
    w, _ = _build(tmp_path, keep=True)
    yield w
    w.close()


def _key(key, text=""):
    return QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text)


# ── initialization ────────────────────────────────────────────────────────────


def test_initialization(win):
    assert win.windowTitle() == "LinxPad"
    assert win.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert win._nav.in_folder is False
    assert win._selected == 0
    assert win._pages.count() == 3
    assert win._static_title.text() == "Applications"


def test_initialization_fullscreen(tmp_path, qapp):
    w, _ = _build(tmp_path, keep=False, extra="fullscreen=yes\n")
    try:
        assert w._settings.fullscreen
    finally:
        w.close()


def test_trigger_rescan(tmp_path, qapp):
    w, worker = _build(tmp_path, keep=False)
    try:
        w.trigger_rescan()
        assert worker.scan_requests == 1
    finally:
        w.close()


def test_scan_done_refreshes_only_without_search(win):
    with (
        patch.object(win.state, "apply_scan_results", return_value=True),
        patch.object(win, "refresh_display") as r,
    ):
        win._on_scan_done([])
        assert r.call_count == 1
        win._search.setText("x")
        win._on_scan_done([])
        assert r.call_count == 1


# ── show / hide ───────────────────────────────────────────────────────────────


def test_show_event_resets_state_when_not_keeping(win):
    win._on_grid_item_clicked("f1", "folder")
    win._search.setText("abc")
    win.hide()
    win.show()
    assert win._nav.in_folder is False
    assert win._search.text() == ""
    assert win._static_title.text() == "Applications"


def test_show_event_keeps_state_when_keeping(win_keep):
    win_keep._on_grid_item_clicked("f1", "folder")
    win_keep.hide()
    win_keep.show()
    assert win_keep._nav.in_folder is True


def test_hide_self_clears_search_when_not_keeping(win):
    win._search.setText("abc")
    win._hide_self()
    assert win._search.text() == ""
    assert not win.isVisible()


def test_hide_self_keeps_search_when_keeping(win_keep):
    win_keep._search.setText("abc")
    win_keep._hide_self()
    assert win_keep._search.text() == "abc"
    assert not win_keep.isVisible()


def test_show_window_variants(win):
    win.hide()
    win.show_window()
    assert win.isVisible()
    win._search.setText("abc")
    win.show_window()
    assert win._pages.currentWidget() is win._search_view
    win._settings._values["fullscreen"] = "yes"
    with patch.object(win, "showFullScreen") as fs:
        win.show_window()
        fs.assert_called_once()


# ── keyboard ──────────────────────────────────────────────────────────────────


def test_escape_clears_search_first(win):
    win._search.setText("abc")
    win.keyPressEvent(_key(Qt.Key.Key_Escape))
    assert win._search.text() == ""


def test_escape_exits_folder(win):
    win._on_grid_item_clicked("f1", "folder")
    win.keyPressEvent(_key(Qt.Key.Key_Escape))
    assert win._nav.in_folder is False


def test_escape_hides_and_resets_when_not_keeping(win):
    win.show()
    with patch.object(win, "reset_view_state", wraps=win.reset_view_state) as r:
        win.keyPressEvent(_key(Qt.Key.Key_Escape))
        r.assert_called_once()
    assert not win.isVisible()


def test_escape_hides_without_reset_when_keeping(win_keep):
    win_keep.show()
    with patch.object(win_keep, "reset_view_state") as r:
        win_keep.keyPressEvent(_key(Qt.Key.Key_Escape))
        r.assert_not_called()
    assert not win_keep.isVisible()


def test_tab_toggles_search_focus(win):
    win.show()
    with patch.object(win._search, "setFocus") as sf:
        win.keyPressEvent(_key(Qt.Key.Key_Tab))
        sf.assert_called_once()
    with (
        patch.object(win._search, "hasFocus", return_value=True),
        patch.object(win, "setFocus") as f,
    ):
        win.keyPressEvent(_key(Qt.Key.Key_Tab))
        f.assert_called_once()


def test_page_keys(win):
    with (
        patch.object(win._grid_view, "prev_page") as p,
        patch.object(win._grid_view, "next_page") as n,
    ):
        win.keyPressEvent(_key(Qt.Key.Key_PageUp))
        win.keyPressEvent(_key(Qt.Key.Key_PageDown))
        p.assert_called_once()
        n.assert_called_once()


def test_arrow_keys_move_selection(win):
    win.show()
    scene = win._grid_view.current_scene()
    count = len([i for i in scene.icon_items if i._state not in ("ghost", "dragging")])
    assert count >= 2
    win.keyPressEvent(_key(Qt.Key.Key_Right))
    assert win._selected == 1
    win.keyPressEvent(_key(Qt.Key.Key_Left))
    assert win._selected == 0
    win.keyPressEvent(_key(Qt.Key.Key_Left))
    assert win._selected == count - 1
    win._selected = 0
    win.keyPressEvent(_key(Qt.Key.Key_Down))
    win.keyPressEvent(_key(Qt.Key.Key_Up))
    assert 0 <= win._selected < count


def test_arrow_without_scene_or_icons(win):
    with patch.object(win._grid_view, "current_scene", return_value=None):
        win._handle_arrow(Qt.Key.Key_Right)
        win._handle_enter()
    empty = MagicMock(icon_items=[])
    with patch.object(win._grid_view, "current_scene", return_value=empty):
        win._handle_arrow(Qt.Key.Key_Right)
        win._handle_enter()


def test_up_down_in_search_highlights_rows(win):
    win._search.setText("a")
    win._search_view.rows = [MagicMock(), MagicMock()]
    win._search_view.selected = 0
    with patch.object(win._search_view, "highlight") as h:
        win.keyPressEvent(_key(Qt.Key.Key_Down))
        h.assert_called_with(1)
        win.keyPressEvent(_key(Qt.Key.Key_Up))
        h.assert_called_with(0)


def test_printable_key_goes_to_search(win):
    win.show()
    win.keyPressEvent(_key(Qt.Key.Key_A, "a"))
    assert win._search.text() == "a"


def test_unhandled_key_falls_through(win):
    win._search.setText("a")
    win.keyPressEvent(_key(Qt.Key.Key_F1))


def test_enter_launches_selected_app(win):
    win.show()
    with patch(
        "linxpad.ui.window.ApplicationLauncher.launch", return_value=(True, "")
    ) as mock_launch:
        win.keyPressEvent(_key(Qt.Key.Key_Return))
        mock_launch.assert_called_once()
    assert not win.isVisible()


def test_enter_in_search(win):
    win._search.setText("a")
    row = MagicMock()
    win._search_view.rows = [row]
    win._search_view.selected = 0
    win._handle_enter()
    row._on_click.assert_called_once()
    win._search_view.rows = []
    with patch.object(win._search_view, "launch_first") as lf:
        win._handle_enter()
        lf.assert_called_once()


def test_launch_failure_shows_warning(win):
    with (
        patch("linxpad.ui.window.ApplicationLauncher.launch", return_value=(False, "boom")),
        patch("linxpad.ui.window.QMessageBox.warning") as w,
    ):
        win._launch_app("a3")
        w.assert_called_once()


# ── mouse ─────────────────────────────────────────────────────────────────────


def _press(win, target):
    with patch.object(QApplication, "widgetAt", return_value=target):
        win.mousePressEvent(
            QMouseEvent(
                QEvent.Type.MouseButtonPress,
                QPointF(1, 1),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )


def test_background_click_hides_and_resets(win):
    win.show()
    _press(win, None)
    assert not win.isVisible()


def test_background_click_clears_search(win):
    win._search.setText("abc")
    win._on_background_click()
    assert win._search.text() == ""


def test_background_click_exits_folder(win):
    win._on_grid_item_clicked("f1", "folder")
    win._on_background_click()
    assert win._nav.in_folder is False


def test_background_click_keep_state_does_not_reset(win_keep):
    with patch.object(win_keep, "reset_view_state") as r:
        win_keep._on_background_click()
        r.assert_not_called()


def test_mouse_press_on_search_and_grid_forwarded(win):
    _press(win, win._search)
    _press(win, win._grid_view)
    _press(win, win._folder_view)


def test_mouse_press_on_inline_title_starts_edit(win):
    win._on_grid_item_clicked("f1", "folder")
    with patch.object(win._inline_title, "start_edit") as se:
        _press(win, win._inline_title)
        se.assert_called_once()


def test_folder_rename(win):
    win._on_grid_item_clicked("f1", "folder")
    win._on_folder_rename("New")
    assert win.state.folders["f1"].name == "New"
    win._on_folder_rename("")
    assert win.state.folders["f1"].name == "New"


# ── reset_view_state integration ──────────────────────────────────────────────


def test_reset_view_state_keep_no(win):
    win._on_grid_item_clicked("f1", "folder")
    win._search.setText("abc")
    win._on_search("abc")
    win._selected = 3
    win.reset_view_state()
    assert win._nav.in_folder is False
    assert win._nav.folder_id is None
    assert win._search.text() == ""
    assert win._selected == 0
    assert win._pages.currentIndex() == 0
    assert win._static_title.text() == "Applications"
    assert not win._search_timer.isActive()


# ── other handlers ────────────────────────────────────────────────────────────


def test_on_search_empty_and_nonempty(win):
    win._on_search("abc")
    assert win._static_title.text() == "Search Results"
    win._on_search("  ")
    assert win._static_title.text() == "Applications"


def test_folder_header_and_folder_click(win):
    win._on_grid_item_clicked("f1", "folder")
    assert win._inline_title.isVisibleTo(win)
    win._on_folder_item_clicked("f1", "folder")
    assert win._nav.in_folder
    win._on_folder_background_click()
    assert not win._nav.in_folder


def test_page_changed_and_move_handlers(win):
    win._on_page_changed(0)
    assert win._nav.current_page == 0
    win._on_move_to_page("a3", 0)
    win._on_move_to_slot("a3", 0)
    win._on_reorder("a3", "a4", "before")
    win._on_folder_reorder("a1", "a2", "before")


def test_button_drop_creates_and_adds_to_folder(win):
    win._on_button_drop("a3", "f1", "folder")
    assert "a3" in win.state.folders["f1"].app_ids
    win._on_button_drop("a4", "a3", "app")


def test_flip_zones_show_hide(win):
    win._show_flip_zones()
    assert win._flip_left.isVisibleTo(win._flip_left.parent())
    win._hide_flip_zones()
    assert not win._flip_left.isVisibleTo(win._flip_left.parent())


def test_window_drag_drop_remove_from_folder(win):
    win._on_grid_item_clicked("f1", "folder")
    mime = QMimeData()
    mime.setText("item:a1")
    ev = MagicMock()
    ev.mimeData.return_value = mime
    win.dragEnterEvent(ev)
    ev.acceptProposedAction.assert_called()
    win.dragMoveEvent(ev)
    win.dropEvent(ev)
    assert win.state.apps["a1"].folder_id is None

    win._nav.exit_folder()
    ev2 = MagicMock()
    ev2.mimeData.return_value = mime
    win.dragEnterEvent(ev2)
    win.dragMoveEvent(ev2)
    win.dropEvent(ev2)
    assert ev2.ignore.call_count == 3


def test_open_settings_and_close(win):
    win._open_settings()
    assert win._settings_view.isVisibleTo(win.centralWidget())
    win._open_settings()
    with patch("os.execv") as ex, patch.object(win._settings, "save"):
        win._on_settings_closed(5, 4, 10, 80, True, True)
        ex.assert_called_once()
    assert win._settings._values["keep-previous-state"] == "yes"


# ── flip zones (drop handlers) ────────────────────────────────────────────────


def _handlers(label):
    from linxpad.ui.event_filters import DropTargetFilter

    f = label.findChild(DropTargetFilter)
    h = f._handlers
    return (
        h[QEvent.Type.DragEnter],
        h[QEvent.Type.DragLeave],
        h[QEvent.Type.DragMove],
        h[QEvent.Type.Drop],
    )


def _drag_event(text="item:a3"):
    mime = QMimeData()
    mime.setText(text)
    ev = MagicMock()
    ev.mimeData.return_value = mime
    return ev


def test_flip_zone_drag_enter_leave_move(win):
    r_enter, r_leave, r_move, _ = _handlers(win._flip_right)
    l_enter, l_leave, _, _ = _handlers(win._flip_left)

    bad = _drag_event("nope")
    r_enter(bad)
    bad.ignore.assert_called_once()

    ev = _drag_event()
    r_enter(ev)
    assert win._flip_right.text() == "+"
    ev.acceptProposedAction.assert_called_once()
    r_move(ev)
    r_leave(ev)
    assert win._flip_right.text() == "▶"

    ev = _drag_event()
    l_enter(ev)
    ev.ignore.assert_called_once()
    l_leave(ev)
    assert win._flip_left.text() == "◀"

    with (
        patch.object(type(win._grid_view), "current_page", new=1),
        patch.object(type(win._grid_view), "page_count", new=3),
    ):
        for enter in (l_enter, r_enter):
            ev = _drag_event()
            enter(ev)
            ev.acceptProposedAction.assert_called_once()

    only_self = _drag_event("item:a3")
    with patch.object(win.state, "get_main_items_by_page", return_value=[[{"id": "a3"}]]):
        r_enter(only_self)
        only_self.ignore.assert_called_once()


def test_flip_zone_drop(win):
    _, _, _, r_drop = _handlers(win._flip_right)
    _, _, _, l_drop = _handlers(win._flip_left)

    bad = _drag_event("nope")
    r_drop(bad)
    bad.ignore.assert_called_once()

    ev = _drag_event("item:a3")
    r_drop(ev)  # new-page branch
    ev.acceptProposedAction.assert_called_once()

    ev = _drag_event("item:a3")
    l_drop(ev)  # previous-page branch, move fails or succeeds
    ev.acceptProposedAction.assert_called_once()

    with patch.object(win.state, "move_to_first_empty_slot", return_value=True):
        ev = _drag_event("item:a3")
        l_drop(ev)
        ev.acceptProposedAction.assert_called_once()
        with (
            patch.object(type(win._grid_view), "current_page", new=0),
            patch.object(type(win._grid_view), "page_count", new=3),
        ):
            ev = _drag_event("item:a3")
            r_drop(ev)


def test_flip_timer_flips_pages(win):
    from PyQt6.QtCore import QTimer

    for label, name in ((win._flip_left, "prev_page"), (win._flip_right, "next_page")):
        timer = label.findChild(QTimer)
        with patch.object(win._grid_view, name) as m:
            timer.timeout.emit()
            m.assert_called_once()


def test_slide_pages_and_show_grid(win):
    win._nav.enter_folder("f1")
    win._show_grid()
    win._nav.exit_folder()
    win._show_grid()
    win._slide_pages(win._folder_view, win._pages.widget(0), direction=-1)


def test_save_warning_once_per_failure_streak(win):
    """**Validates: Requirements 2.6**"""
    with patch("linxpad.ui.window.QMessageBox.warning") as warn:
        win.state.last_save_ok = False
        win._check_save_result()
        win._check_save_result()
        assert warn.call_count == 1
        assert win._save_warning_shown is True
        win.state.last_save_ok = True
        win._check_save_result()
        assert win._save_warning_shown is False
        win.state.last_save_ok = False
        win._check_save_result()
        assert warn.call_count == 2


def test_launch_app_prefers_desktop_id_over_exec(win):
    win.state.apps["a3"].desktop_id = "gamma.desktop"
    with (
        patch("linxpad.ui.window.ApplicationLauncher.launch", return_value=(True, "")) as m,
        patch.object(win, "_hide_self"),
    ):
        win._launch_app("a3")
    m.assert_called_once_with("gamma.desktop")


def test_launch_app_falls_back_to_exec_without_desktop_id(win):
    win.state.apps["a3"].desktop_id = None
    with (
        patch("linxpad.ui.window.ApplicationLauncher.launch", return_value=(True, "")) as m,
        patch.object(win, "_hide_self"),
    ):
        win._launch_app("a3")
    m.assert_called_once_with("a3.desktop")
