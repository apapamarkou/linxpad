"""Reusable QObject event filters (replace per-instance event handler patching)."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QEvent, QObject


class MousePressFilter(QObject):
    """Invoke ``callback(event)`` on mouse press and consume the event."""

    def __init__(self, target: QObject, callback: Callable):
        super().__init__(target)
        self._callback = callback
        target.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.MouseButtonPress:
            self._callback(event)
            return True
        return False


class ResizeFilter(QObject):
    """Invoke ``callback(event)`` on resize without consuming the event."""

    def __init__(self, target: QObject, callback: Callable):
        super().__init__(target)
        self._callback = callback
        target.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            self._callback(event)
        return False


class DropTargetFilter(QObject):
    """Dispatch drag enter/leave/move/drop events to callbacks and consume them."""

    def __init__(
        self,
        target: QObject,
        on_enter: Callable,
        on_leave: Callable,
        on_move: Callable,
        on_drop: Callable,
    ):
        super().__init__(target)
        self._handlers = {
            QEvent.Type.DragEnter: on_enter,
            QEvent.Type.DragLeave: on_leave,
            QEvent.Type.DragMove: on_move,
            QEvent.Type.Drop: on_drop,
        }
        target.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        handler = self._handlers.get(event.type())
        if handler is None:
            return False
        handler(event)
        return True
