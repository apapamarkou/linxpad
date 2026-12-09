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

import configparser
import glob
import logging
import os
import subprocess
import xml.etree.ElementTree as ET
from collections import OrderedDict

logger = logging.getLogger(__name__)

_SEARCH_PATHS = [
    "/usr/share/icons",
    "/usr/share/pixmaps",
    os.path.expanduser("~/.local/share/icons"),
]
_THEME_PRIORITY = {"breeze-dark": 4, "breeze": 3, "hicolor": 2}
_VALID_EXTS = {".png", ".svg", ".svgz"}


def detect_icon_theme(
    _kdeglobals: str | None = None,
    _xfce_xml: str | None = None,
    _lxsession_glob: str | None = None,
) -> str | None:
    """Return the active icon theme name from the desktop environment, or None.

    Checks sources in order: KDE/Plasma, XFCE, LXDE/LXQt, GNOME/Cinnamon.
    Never raises; all failures are silenced and fall through to the next source.

    Optional keyword arguments allow callers to override the default config
    paths for testing:
        _kdeglobals       — path to kdeglobals (default: ~/.config/kdeglobals)
        _xfce_xml         — path to xsettings.xml
        _lxsession_glob   — glob pattern for LXDE desktop.conf files
    """
    # 1. KDE/Plasma
    kde_path = _kdeglobals or os.path.expanduser("~/.config/kdeglobals")
    if os.path.isfile(kde_path):
        try:
            cfg = configparser.ConfigParser(strict=False)
            cfg.read(kde_path)
            if cfg.has_section("Icons") and cfg.has_option("Icons", "Theme"):
                return cfg["Icons"]["Theme"].strip()
        except Exception:
            pass

    # 2. XFCE
    xfce_path = _xfce_xml or os.path.expanduser(
        "~/.config/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml"
    )
    if os.path.isfile(xfce_path):
        try:
            tree = ET.parse(xfce_path)
            node = tree.getroot().find("./property[@name='Net']/property[@name='IconThemeName']")
            if node is not None and "value" in node.attrib:
                return node.attrib["value"].strip()
        except ET.ParseError:
            pass
        except Exception:
            pass

    # 3. LXDE/LXQt
    lx_glob = _lxsession_glob or os.path.expanduser("~/.config/lxsession/*/desktop.conf")
    for conf_path in sorted(glob.glob(lx_glob)):
        try:
            cfg = configparser.ConfigParser(strict=False)
            cfg.read(conf_path)
            if cfg.has_section("GTK") and cfg.has_option("GTK", "sNet/IconThemeName"):
                return cfg["GTK"]["sNet/IconThemeName"].strip()
        except Exception:
            pass

    # 4. GNOME/Cinnamon
    try:
        result = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "icon-theme"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode == 0:
            return result.stdout.strip().strip("'\"")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    return None


class IconResolver:
    MAX_CACHE_ENTRIES = 500
    MAX_CACHE_SIZE_MB = 50
    _LOG_EVERY = 100

    def __init__(self, detected_theme: str | None = None):
        self._theme = detected_theme.lower() if detected_theme else ""
        self._theme_priority = dict(_THEME_PRIORITY)
        if detected_theme is not None:
            self._theme_priority[detected_theme.lower()] = 5
        # Level 1: (icon_name, theme, size) -> path | None
        self._path_cache: OrderedDict = OrderedDict()
        # Level 2: base dir -> (stem index, {dir: mtime})
        self._walk_cache: dict[str, tuple[dict[str, list[str]], dict[str, float]]] = {}
        # Level 3: (icon_path, size) -> QPixmap
        self._pixmap_cache: OrderedDict = OrderedDict()
        self._pixmap_sizes: dict = {}
        self._stats = {"hits": 0, "misses": 0, "evictions": 0, "current_size_bytes": 0}

    # ── public API ────────────────────────────────────────────────────────────

    def resolve(self, icon_name: str | None, size: int = 0) -> str | None:
        if not icon_name:
            return None
        key = (icon_name, self._theme, size)
        if key in self._path_cache:
            cached = self._path_cache[key]
            if cached is None or os.path.exists(cached):
                self._path_cache.move_to_end(key)
                self._record(hit=True)
                return cached
            del self._path_cache[key]  # stale: file vanished

        self._record(hit=False)
        result = self._find(icon_name, size) if size else self._find(icon_name)
        self._path_cache[key] = result
        while len(self._path_cache) > self.MAX_CACHE_ENTRIES:
            self._path_cache.popitem(last=False)
            self._stats["evictions"] += 1
        return result

    def get_pixmap(self, icon_path: str, size: int):
        """Return a cached QPixmap scaled to ``size`` for ``icon_path`` (None if unloadable)."""
        from PyQt6.QtCore import QRectF, Qt
        from PyQt6.QtGui import QPainter, QPixmap
        from PyQt6.QtSvg import QSvgRenderer

        key = (icon_path, size)
        if key in self._pixmap_cache:
            self._pixmap_cache.move_to_end(key)
            self._record(hit=True)
            return self._pixmap_cache[key]

        self._record(hit=False)
        if icon_path.lower().endswith((".svg", ".svgz")):
            renderer = QSvgRenderer(icon_path)
            if not renderer.isValid():
                return None
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            p = QPainter(pixmap)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            vp = renderer.viewBoxF()
            if vp.isNull() or vp.width() == 0:
                renderer.render(p, QRectF(0, 0, size, size))
            else:
                aspect = vp.width() / vp.height()
                s = float(size)
                if aspect >= 1.0:
                    w, h = s, s / aspect
                else:
                    w, h = s * aspect, s
                x = (s - w) / 2.0
                y = (s - h) / 2.0
                renderer.render(p, QRectF(x, y, w, h))
            p.end()
        else:
            pixmap = QPixmap(icon_path)
            if pixmap.isNull():
                return None
            pixmap = pixmap.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        nbytes = pixmap.width() * pixmap.height() * 4
        self._evict_if_needed(nbytes)
        self._pixmap_cache[key] = pixmap
        self._pixmap_sizes[key] = nbytes
        self._stats["current_size_bytes"] += nbytes
        return pixmap

    def cache_stats(self) -> dict:
        total = self._stats["hits"] + self._stats["misses"]
        return {
            **self._stats,
            "hit_rate": self._stats["hits"] / total * 100 if total else 0.0,
            "miss_rate": self._stats["misses"] / total * 100 if total else 0.0,
            "entries": len(self._pixmap_cache),
            "path_entries": len(self._path_cache),
        }

    def clear_cache(self) -> None:
        self._path_cache.clear()
        self._walk_cache.clear()
        self._pixmap_cache.clear()
        self._pixmap_sizes.clear()
        self._stats["current_size_bytes"] = 0

    # ── cache internals ───────────────────────────────────────────────────────

    def _record(self, hit: bool) -> None:
        self._stats["hits" if hit else "misses"] += 1
        total = self._stats["hits"] + self._stats["misses"]
        if total % self._LOG_EVERY == 0:
            s = self.cache_stats()
            logger.info(
                "Icon cache stats: hit_rate=%.1f%%, miss_rate=%.1f%%, entries=%d, "
                "size=%.1fMB, evictions=%d",
                s["hit_rate"],
                s["miss_rate"],
                s["entries"],
                s["current_size_bytes"] / (1024 * 1024),
                s["evictions"],
            )

    def _evict_if_needed(self, incoming: int) -> None:
        max_bytes = self.MAX_CACHE_SIZE_MB * 1024 * 1024
        while self._pixmap_cache and (
            len(self._pixmap_cache) >= self.MAX_CACHE_ENTRIES
            or self._stats["current_size_bytes"] + incoming > max_bytes
        ):
            key, _ = self._pixmap_cache.popitem(last=False)
            self._stats["current_size_bytes"] -= self._pixmap_sizes.pop(key, 0)
            self._stats["evictions"] += 1

    def _walk_index(self, base: str) -> dict[str, list[str]]:
        """Return stem -> [paths] for ``base``, re-walking if any directory mtime changed."""
        cached = self._walk_cache.get(base)
        if cached is not None:
            index, mtimes = cached
            try:
                if all(os.stat(d).st_mtime == m for d, m in mtimes.items()):
                    return index
            except OSError:
                pass
        index = {}
        mtimes = {}
        for root, _, files in os.walk(base):
            try:
                mtimes[root] = os.stat(root).st_mtime
            except OSError:
                continue
            for f in files:
                stem, ext = os.path.splitext(f)
                if ext.lower() in _VALID_EXTS:
                    index.setdefault(stem, []).append(os.path.join(root, f))
        self._walk_cache[base] = (index, mtimes)
        return index

    def _find(self, icon_name: str, size: int = 0) -> str | None:
        if os.path.isabs(icon_name) and os.path.exists(icon_name):
            return icon_name

        candidates = []
        for base in _SEARCH_PATHS:
            if not os.path.isdir(base):
                continue
            for full in self._walk_index(base).get(icon_name, ()):
                theme_score = next(
                    (p for t, p in self._theme_priority.items() if f"/{t}/" in full), 0
                )
                candidates.append((self._parse_size(full), theme_score, full))

        if not candidates:
            return None
        candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return self._select_best_match([c[2] for c in candidates], self._theme, size)

    def _select_best_match(self, candidates: list[str], theme: str, size: int) -> str:
        """Pick by priority: theme+size, theme only, size only, first available."""
        theme_seg = f"/{theme.lower()}/" if theme else None
        want_size = size if size > 0 else None

        def in_theme(p: str) -> bool:
            return theme_seg is not None and theme_seg in p.lower()

        def at_size(p: str) -> bool:
            return want_size is not None and self._parse_size(p) == want_size

        for rank in (
            lambda p: in_theme(p) and at_size(p),
            in_theme,
            at_size,
            lambda p: True,
        ):
            for p in candidates:
                if rank(p):
                    return p
        raise ValueError("no candidates")

    @staticmethod
    def _parse_size(path: str) -> int:
        parts = path.split(os.sep)
        if "scalable" in parts:
            return 9999
        for p in parts:
            if "x" in p:
                halves = p.split("x")
                if (
                    len(halves) == 2
                    and halves[0].isdigit()
                    and halves[1].isdigit()
                    and int(halves[0]) == int(halves[1])
                ):
                    return int(halves[0])
            elif p.isdigit():
                return int(p)
        return 0
