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

"""Icon loading utilities — renders QPixmap / QIcon, creates no widgets."""

import os

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication, QMainWindow


def _device_ratio() -> float:
    """Pixel density of the screen the application window is on."""
    windows = QApplication.topLevelWidgets()
    window = next((w for w in windows if isinstance(w, QMainWindow)), None)
    screen = window.screen() if window else QGuiApplication.primaryScreen()
    return screen.devicePixelRatio() if screen else 1.0


def blank_pixmap(size: int) -> QPixmap:
    """A ``size`` x ``size`` logical pixmap with the screen's pixel density."""
    ratio = _device_ratio()
    pix = QPixmap(round(size * ratio), round(size * ratio))
    pix.setDevicePixelRatio(ratio)
    return pix


def draw_fitted(painter: QPainter, pix: QPixmap, x: float, y: float, box: int) -> None:
    """Draw ``pix`` centred in a logical ``box`` x ``box`` square, keeping aspect."""
    target = pix.deviceIndependentSize()
    target.scale(box, box, Qt.AspectRatioMode.KeepAspectRatio)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawPixmap(
        QRectF(
            x + (box - target.width()) / 2,
            y + (box - target.height()) / 2,
            target.width(),
            target.height(),
        ),
        pix,
        QRectF(pix.rect()),
    )


def make_pixmap(path: str, size: int) -> QPixmap:
    if path.lower().endswith((".svg", ".svgz")):
        renderer = QSvgRenderer(path)
        if renderer.isValid():
            pix = blank_pixmap(size)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            vp = renderer.viewBoxF()
            if vp.isNull() or vp.width() == 0:
                renderer.render(p, QRectF(0, 0, size, size))
            else:
                aspect = vp.width() / vp.height()
                if aspect >= 1.0:
                    w, h = float(size), size / aspect
                else:
                    w, h = size * aspect, float(size)
                x = (size - w) / 2
                y = (size - h) / 2
                renderer.render(p, QRectF(x, y, w, h))
            p.end()
            return pix
    ratio = _device_ratio()
    pix = QPixmap(path).scaled(
        round(size * ratio),
        round(size * ratio),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    pix.setDevicePixelRatio(ratio)
    return pix


def _fallback(size: int, letter: str) -> QPixmap:
    pix = blank_pixmap(size)
    pix.fill(QColor("#2d2d2d"))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QColor("#ffffff"))
    f = QFont()
    f.setBold(True)
    f.setPointSize(max(8, int(size * 0.4)))
    p.setFont(f)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, letter)
    p.end()
    return pix


def load_app_icon(label, item: dict, size: int, icon_resolver=None) -> None:
    """Load an app icon into a QLabel with fallback chain."""
    label.setPixmap(app_pixmap(item, size, icon_resolver))


def app_pixmap(item: dict, size: int, icon_resolver=None) -> QPixmap:
    """Return a QPixmap for an app item (no QLabel needed)."""
    icon_path = item.get("icon")
    icon_name = item.get("icon_name")

    if icon_path and os.path.exists(icon_path):
        pix = make_pixmap(icon_path, size)
        if not pix.isNull():
            return pix
    if icon_name:
        qi = QIcon.fromTheme(icon_name)
        if not qi.isNull():
            return qi.pixmap(QSize(size, size), _device_ratio())
    if icon_name and icon_resolver:
        resolved = icon_resolver.resolve_cached(icon_name)
        if resolved and os.path.exists(resolved):
            pix = make_pixmap(resolved, size)
            if not pix.isNull():
                return pix

    return _fallback(size, (item.get("name") or "?")[0].upper())


def load_folder_icon(label, size: int) -> None:
    """Load a folder icon into a QLabel."""
    pix = folder_pixmap(size)
    label.setPixmap(pix)


def folder_collage_pixmap(children: list[dict], size: int, icon_resolver=None) -> QPixmap:
    """2×2 collage of up to 4 child app icons on a rounded folder background."""
    pix = blank_pixmap(size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded background
    from PyQt6.QtGui import QPainterPath

    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, size * 0.18, size * 0.18)
    p.fillPath(path, QColor(80, 80, 80, 200))

    n = min(len(children), 4)
    pad = int(size * 0.12)
    gap = int(size * 0.04)
    child_size = (size - 2 * pad - gap) // 2

    for i, child in enumerate(children[:n]):
        col, row = i % 2, i // 2
        x = pad + col * (child_size + gap)
        y = pad + row * (child_size + gap)
        child_px = app_pixmap(child, child_size, icon_resolver)
        draw_fitted(p, child_px, x, y, child_size)

    p.end()
    return pix


def folder_pixmap(size: int) -> QPixmap:
    """Return a QPixmap for a folder."""
    qi = QIcon.fromTheme("folder")
    if not qi.isNull():
        return qi.pixmap(QSize(size, size), _device_ratio())
    return _fallback(size, "📁")


def set_icon_theme(theme_name: str | None) -> None:
    """Set Qt's global icon theme so QIcon.fromTheme() uses the correct theme.

    Call once at application startup, after QApplication is created and before
    any icon lookups. On desktops where Qt cannot auto-detect the theme (KDE,
    XFCE, LXDE/LXQt), this ensures fromTheme() targets the user's real theme
    instead of falling back to hicolor.

    When theme_name is None this function is a no-op, preserving the existing
    behaviour on environments where theme detection is unavailable.
    """
    if theme_name is not None:
        QIcon.setThemeName(theme_name)
