"""Tests for FolderView and InlineTitle."""

import pytest

pytest.importorskip("PyQt6")
from PyQt6.QtCore import QEvent, QMimeData, QPointF, Qt
from PyQt6.QtGui import QKeyEvent

from linxpad.ui.components.inline_title import InlineTitle
from linxpad.ui.views.folder_view import FolderView

_ITEMS = [
    {"id": f"app{i}", "name": f"App {i}", "type": "app", "exec": f"app{i}.desktop"}
    for i in range(4)
]


class _FakeEvent:
    def __init__(self, text=None, pos=(5, 5)):
        self._mime = QMimeData()
        if text is not None:
            self._mime.setText(text)
        self._pos = pos
        self.accepted = None

    def mimeData(self):
        return self._mime

    def position(self):
        return QPointF(*self._pos)

    def acceptProposedAction(self):
        self.accepted = True

    def ignore(self):
        self.accepted = False


def _view():
    v = FolderView(3, 11, 10, None)
    v.resize(400, 300)
    v.load_items(_ITEMS, 80)
    return v


class TestInlineTitle:
    def test_commit_with_text(self, qapp):
        t = InlineTitle()
        got = []
        t.set_text("Old")
        t.start_edit(got.append)
        t._edit.setText("  New  ")
        t._commit()
        assert got == ["New"]
        assert t._label.text() == "New"

    def test_commit_empty_uses_default(self, qapp):
        t = InlineTitle()
        got = []
        t.start_edit(got.append)
        t._edit.setText("")
        t._commit()
        assert got == [InlineTitle._DEFAULT_NAME]

    def test_cancel_returns_to_label(self, qapp):
        t = InlineTitle()
        t.start_edit(lambda n: None)
        assert t.currentWidget() is t._edit
        t._cancel()
        assert t.currentWidget() is t._label

    def test_event_filter_keys(self, qapp):
        t = InlineTitle()
        got = []
        t.start_edit(got.append)
        t._edit.setText("X")
        enter = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
        assert t.eventFilter(t._edit, enter) is True
        assert got == ["X"]
        t.start_edit(got.append)
        esc = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        assert t.eventFilter(t._edit, esc) is True
        assert t.currentWidget() is t._label
        t.start_edit(got.append)
        focus_out = QEvent(QEvent.Type.FocusOut)
        assert t.eventFilter(t._edit, focus_out) is False
        assert len(got) == 2
        assert t.eventFilter(t._label, focus_out) is False


class TestFolderView:
    def test_load_items_and_resize(self, qapp):
        v = _view()
        assert v._scene is not None
        v.resize(700, 500)
        assert v._cell >= 40

    def test_resize_without_scene(self, qapp):
        v = FolderView(3, 11, 10, None)
        v.resize(300, 300)

    def test_drag_enter_accepts_item(self, qapp):
        v = _view()
        ev = _FakeEvent("item:app1")
        v.dragEnterEvent(ev)
        assert ev.accepted is True
        assert v._drag.active

    def test_drag_enter_rejects_other(self, qapp):
        v = _view()
        ev = _FakeEvent("hello")
        v.dragEnterEvent(ev)
        assert ev.accepted is False

    def test_drag_move_inactive_ignored(self, qapp):
        v = _view()
        ev = _FakeEvent()
        v.dragMoveEvent(ev)
        assert ev.accepted is False

    def test_drag_move_leave_drop(self, qapp):
        v = _view()
        v.dragEnterEvent(_FakeEvent("item:app1"))
        mv = _FakeEvent()
        v.dragMoveEvent(mv)
        assert mv.accepted is True
        v.dragLeaveEvent(_FakeEvent())
        assert not v._drag.active

    def test_drop_inactive_ignored(self, qapp):
        v = _view()
        ev = _FakeEvent()
        v.dropEvent(ev)
        assert ev.accepted is False

    def test_drop_active_accepts(self, qapp):
        v = _view()
        v.dragEnterEvent(_FakeEvent("item:app1"))
        ev = _FakeEvent(pos=(200, 200))
        v.dropEvent(ev)
        assert ev.accepted is True

    def test_start_drag_for_missing(self, qapp):
        v = _view()
        v._start_drag_for("nope")
        v._scene = None
        v._start_drag_for("app1")

    def test_pinch_close(self, qapp):
        from PyQt6.QtGui import QNativeGestureEvent, QPointingDevice

        v = _view()
        hits = []
        v.close_requested.connect(lambda: hits.append(1))

        def gesture(val):
            return QNativeGestureEvent(
                Qt.NativeGestureType.ZoomNativeGesture,
                QPointingDevice.primaryPointingDevice(),
                2,
                QPointF(1, 1),
                QPointF(1, 1),
                QPointF(1, 1),
                val,
                QPointF(0, 0),
            )

        assert v.event(gesture(-0.5)) is True
        assert hits == [1]
        assert v.event(gesture(0.2)) is True
        assert v._pinch_accum == 0.0

    def test_background_click_emits(self, qapp):
        from PyQt6.QtGui import QMouseEvent

        v = _view()
        hits = []
        v.background_clicked.connect(lambda: hits.append(1))
        pos = QPointF(390, 290)
        ev = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            pos,
            pos,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        v.mousePressEvent(ev)
        assert hits == [1]
