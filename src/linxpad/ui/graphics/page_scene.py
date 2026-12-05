#  _     _                            _
# | |   (_)_ __ __  ___ __   __ _  __| |
# | |   | | '_ \\ \/ / '_ \ / _` |/ _` |
# | |___| | | | |>  <| |_) | (_| | (_| |
# |_____|_|_| |_/_/\_\ .__/ \__,_|\__,_|
#                    |_|
#
# Author: Andrianos Papamarkou
# Licence: GPL3
# https://github.com/apapamarkou/linxpad
# https://apapamarkou.github.io/linxpad/

"""PageScene — one QGraphicsScene representing one page of icons.

Responsibilities:
- Own and position IconItems in a cols×rows grid
- Compute cell geometry from scene size
- Provide hit-testing (item at scene point)
- No drag logic, no page navigation
"""

from __future__ import annotations

import json

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtWidgets import QGraphicsScene

from .icon_item import IconItem


def item_hash(item: dict) -> str:
    """Stable hash of an item's metadata, used to detect content changes."""
    return json.dumps(item, sort_keys=True, default=str)


class SceneElementCache:
    """Cache of IconItems keyed by app_id, shared across PageScene rebuilds."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[str, IconItem]] = {}

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, item: dict) -> IconItem | None:
        """Return a cached IconItem if the metadata is unchanged, else None."""
        entry = self._entries.get(item.get("id", ""))
        if entry is None:
            return None
        digest, icon = entry
        if digest != item_hash(item) or item_hash(icon.item) != digest:
            return None
        return icon

    def put(self, item: dict, icon: IconItem) -> None:
        self._entries[item["id"]] = (item_hash(item), icon)

    def prune(self, keep_ids: set[str]) -> None:
        """Drop entries whose app_id is no longer displayed."""
        for key in [k for k in self._entries if k not in keep_ids]:
            del self._entries[key]

    def clear(self) -> None:
        self._entries.clear()


class PageScene(QGraphicsScene):
    """One page of the launcher grid."""

    def __init__(
        self,
        items: list[dict],
        cols: int,
        rows: int,
        cell_size: int,
        font_size: int,
        spacing: int,
        icon_resolver,
        on_item_clicked,
        on_drag_started,
        parent=None,
        element_cache: SceneElementCache | None = None,
    ):
        super().__init__(parent)
        self._cols = cols
        self._rows = rows
        self._cell = cell_size
        self._font_size = font_size
        self._spacing = spacing
        self._icon_resolver = icon_resolver
        self._on_item_clicked = on_item_clicked
        self._on_drag_started = on_drag_started
        self._element_cache = element_cache

        self._items: list[IconItem] = []
        self._populate(items)

    # ── public API ────────────────────────────────────────────────────────────

    @property
    def icon_items(self) -> list[IconItem]:
        return list(self._items)

    def item_at_pos(self, scene_pos: QPointF) -> IconItem | None:
        """Return the visible IconItem whose cell contains scene_pos."""
        for icon in self._items:
            if icon._state != IconItem.GHOST and icon.sceneBoundingRect().contains(scene_pos):
                return icon
        return None

    def item_by_id(self, item_id: str) -> IconItem | None:
        for icon in self._items:
            if icon.item_id == item_id:
                return icon
        return None

    def set_cell_size(self, cell_size: int, font_size: int) -> None:
        self._cell = cell_size
        self._font_size = font_size
        stride = cell_size + self._spacing
        for i, icon in enumerate(self._items):
            icon.set_cell_size(cell_size, font_size)
            icon.setPos(self._cell_pos(i))
        self.setSceneRect(
            QRectF(0, 0, self._cols * stride - self._spacing, self._rows * stride - self._spacing)
        )

    def grid_pos(self, index: int) -> QPointF:
        return self._cell_pos(index)

    def index_at_pos(self, scene_pos: QPointF) -> int:
        stride = self._cell + self._spacing
        col = max(0, min(self._cols - 1, int(scene_pos.x() / stride)))
        row = max(0, min(self._rows - 1, int(scene_pos.y() / stride)))
        return row * self._cols + col

    def count(self) -> int:
        return len(self._items)

    def release_items(self) -> None:
        """Detach all items from this scene so cached items survive its destruction."""
        for icon in self._items:
            self._detach(icon)
            if icon.scene() is self:
                self.removeItem(icon)
        self._items.clear()

    # ── private ───────────────────────────────────────────────────────────────

    def _populate(self, items: list[dict]) -> None:
        for i, item in enumerate(items):
            icon = self._make_icon(item)
            icon.setPos(self._cell_pos(i))
            self.addItem(icon)
            self._items.append(icon)
        stride = self._cell + self._spacing
        self.setSceneRect(
            QRectF(0, 0, self._cols * stride - self._spacing, self._rows * stride - self._spacing)
        )

    @staticmethod
    def _detach(icon: IconItem) -> None:
        for sig in (icon.clicked, icon.drag_started):
            try:
                sig.disconnect()
            except TypeError:
                pass

    def _make_icon(self, item: dict) -> IconItem:
        cache = self._element_cache
        icon = cache.get(item) if cache is not None else None
        if icon is not None:
            owner = icon.scene()
            if owner is not None:
                owner.removeItem(icon)
            self._detach(icon)
            icon.set_item(item)
            if icon._cell != self._cell or icon._font_size != self._font_size:
                icon.set_cell_size(self._cell, self._font_size)
        else:
            icon = self._new_icon(item)
            if cache is not None:
                cache.put(item, icon)
        self._connect(icon, item)
        return icon

    def _connect(self, icon: IconItem, item: dict) -> None:
        icon.clicked.connect(
            lambda item_id, i=item: self._on_item_clicked(item_id, i.get("type", "app"))
        )
        icon.drag_started.connect(self._on_drag_started)

    def _new_icon(self, item: dict) -> IconItem:
        icon = IconItem(
            item=item,
            cell_size=self._cell,
            font_size=self._font_size,
            icon_resolver=self._icon_resolver,
        )
        return icon

    def _cell_pos(self, index: int) -> QPointF:
        row, col = divmod(index, self._cols)
        return QPointF(col * (self._cell + self._spacing), row * (self._cell + self._spacing))
