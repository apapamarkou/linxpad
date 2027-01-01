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
import re
import subprocess
import threading
import xml.etree.ElementTree as ET
from collections import OrderedDict

logger = logging.getLogger(__name__)

_SEARCH_PATHS = [
    "/usr/share/icons",
    "/usr/share/pixmaps",
    os.path.expanduser("~/.local/share/icons"),
    os.path.expanduser("~/.icons"),
    "/usr/local/share/icons",
    os.path.expanduser("~/.local/share/flatpak/exports/share/icons"),
    "/var/lib/flatpak/exports/share/icons",
]
_THEME_PRIORITY = {"breeze-dark": 4, "breeze": 3, "hicolor": 2}
_VALID_EXTS = {".png", ".svg", ".svgz"}
# Smallest raster icon that does not need much upscaling in the grid.
_MIN_SIZE = 128


def _gsettings_theme(schema: str) -> str | None:
    try:
        result = subprocess.run(
            ["gsettings", "get", schema, "icon-theme"],
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip().strip("'\"") or None


def _xfce_theme(path: str) -> str | None:
    if not os.path.isfile(path):
        return None
    try:
        tree = ET.parse(path)
        node = tree.getroot().find("./property[@name='Net']/property[@name='IconThemeName']")
        if node is not None and "value" in node.attrib:
            return node.attrib["value"].strip()
    except (ET.ParseError, OSError, LookupError, ValueError):
        pass
    return None


def detect_icon_theme(
    _kdeglobals: str | None = None,
    _xfce_xml: str | None = None,
    _lxsession_glob: str | None = None,
) -> str | None:
    """Return the active icon theme name from the desktop environment, or None.

    The running desktop's own setting (Cinnamon, MATE, GNOME, XFCE) is checked
    first. Otherwise: KDE/Plasma, XFCE, LXDE/LXQt, GNOME.
    Never raises; all failures are silenced and fall through to the next source.

    Optional keyword arguments allow callers to override the default config
    paths for testing:
        _kdeglobals       — path to kdeglobals (default: ~/.config/kdeglobals)
        _xfce_xml         — path to xsettings.xml
        _lxsession_glob   — glob pattern for LXDE desktop.conf files
    """
    xfce_path = _xfce_xml or os.path.expanduser(
        "~/.config/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml"
    )

    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    theme = None
    if "cinnamon" in desktop:
        theme = _gsettings_theme("org.cinnamon.desktop.interface")
    elif "mate" in desktop.split(":"):
        theme = _gsettings_theme("org.mate.interface")
    elif "gnome" in desktop:
        theme = _gsettings_theme("org.gnome.desktop.interface")
    elif "xfce" in desktop:
        theme = _xfce_theme(xfce_path)
    if theme:
        return theme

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
    theme = _xfce_theme(xfce_path)
    if theme:
        return theme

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

    # 4. GNOME
    return _gsettings_theme("org.gnome.desktop.interface")


class IconResolver:
    MAX_CACHE_ENTRIES = 500
    MAX_CACHE_SIZE_MB = 50
    _LOG_EVERY = 100

    def __init__(self, detected_theme: str | None = None):
        self._theme = detected_theme.lower() if detected_theme else ""
        self._theme_name = detected_theme or ""
        # Guards the caches shared with the scanner thread; never held during disk I/O.
        self._lock = threading.RLock()
        self._generation = 0
        self._chain: list[str] | None = None
        self._validated: set[str] = set()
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
        with self._lock:
            known = key in self._path_cache
            cached = self._path_cache.get(key)
        if known:
            if cached is None or os.path.exists(cached):
                with self._lock:
                    if key in self._path_cache:
                        self._path_cache.move_to_end(key)
                    self._record(hit=True)
                return cached
            with self._lock:
                self._path_cache.pop(key, None)  # stale: file vanished

        with self._lock:
            self._record(hit=False)
        result = self._find(icon_name, size) if size else self._find(icon_name)
        with self._lock:
            self._path_cache[key] = result
            while len(self._path_cache) > self.MAX_CACHE_ENTRIES:
                self._path_cache.popitem(last=False)
                self._stats["evictions"] += 1
        return result

    def resolve_cached(self, icon_name: str | None) -> str | None:
        """Return an already resolved path without touching the icon tree (UI thread)."""
        if not icon_name:
            return None
        with self._lock:
            return self._path_cache.get((icon_name, self._theme, 0))

    def begin_scan(self) -> None:
        """Re-check the icon directories once on the next lookup."""
        with self._lock:
            self._generation += 1
            self._validated.clear()
            self._chain = None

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
        with self._lock:
            self._generation += 1
            self._path_cache.clear()
            self._walk_cache.clear()
            self._validated.clear()
            self._chain = None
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
        """Return stem -> [paths] for ``base``, re-walking if any directory mtime changed.

        Directory mtimes are checked once per scan (see ``begin_scan``).
        """
        with self._lock:
            generation = self._generation
            cached = self._walk_cache.get(base)
            validated = base in self._validated
        if cached is not None:
            index, mtimes = cached
            if validated:
                return index
            try:
                if all(os.stat(d).st_mtime == m for d, m in mtimes.items()):
                    self._mark_validated(base, generation)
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
        with self._lock:
            self._walk_cache[base] = (index, mtimes)
            self._mark_validated(base, generation)
        return index

    def _mark_validated(self, base: str, generation: int) -> None:
        with self._lock:
            # A begin_scan() since the check started means it must be repeated.
            if generation == self._generation:
                self._validated.add(base)

    def _find(self, icon_name: str, size: int = 0) -> str | None:
        if os.path.isabs(icon_name) and os.path.exists(icon_name):
            return icon_name

        candidates = []
        for base in _SEARCH_PATHS:
            if not os.path.isdir(base):
                continue
            for full in self._walk_index(base).get(icon_name, ()):
                theme_score = next(
                    (p for t, p in self._theme_priority.items() if f"/{t}/" in full.lower()), 0
                )
                theme = os.path.relpath(full, base).split(os.sep)[0].lower()
                candidates.append((self._parse_size(full), theme_score, full, theme))

        if not candidates:
            return None
        candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
        if self._theme:
            match = self._from_theme_chain(candidates, size)
            if match:
                return match
        return self._select_best_match([c[2] for c in candidates], self._theme, size)

    def _theme_chain(self) -> list[str]:
        """The active theme, everything it inherits, then hicolor (lowercased)."""
        with self._lock:
            generation = self._generation
            if self._chain is not None:
                return self._chain
        queue: list[str] = [self._theme_name]
        chain: list[str] = []
        while queue:
            name = queue.pop(0)
            if name.lower() in chain or name.lower() == "hicolor":
                continue
            chain.append(name.lower())
            queue.extend(self._inherited(name))
        chain.append("hicolor")
        with self._lock:
            if generation == self._generation:
                self._chain = chain
        return chain

    @staticmethod
    def _inherited(theme: str) -> list[str]:
        for base in _SEARCH_PATHS:
            cfg = configparser.RawConfigParser(strict=False)
            try:
                if not cfg.read(os.path.join(base, theme, "index.theme"), encoding="utf-8"):
                    continue
                value = cfg.get("Icon Theme", "Inherits", fallback="")
            except (configparser.Error, OSError, UnicodeDecodeError):
                continue
            return [t.strip() for t in value.split(",") if t.strip()]
        return []

    def _from_theme_chain(self, candidates: list[tuple], size: int) -> str | None:
        """Best icon from the theme chain; ``candidates`` are sorted largest first.

        The nearest theme with a large enough (or vector) icon wins. If none is
        large enough, the nearest theme's largest icon is used.
        """
        ranked = [[c for c in candidates if c[3] == t] for t in self._theme_chain()]
        wanted = size or _MIN_SIZE
        for group in ranked:
            for found_size, _, path, _ in group:
                if found_size == size and size:
                    return path
            for found_size, _, path, _ in group:
                if found_size >= wanted or path.lower().endswith((".svg", ".svgz")):
                    return path
        return next((group[0][2] for group in ranked if group), None)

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
            scale = 1
            scaled = re.fullmatch(r"(.+)@(\d+)x?", p)
            if scaled:
                p, scale = scaled[1], int(scaled[2])
            if "x" in p:
                halves = p.split("x")
                if (
                    len(halves) == 2
                    and halves[0].isdigit()
                    and halves[1].isdigit()
                    and int(halves[0]) == int(halves[1])
                ):
                    return int(halves[0]) * scale
            elif p.isdigit():
                return int(p) * scale
        return 0
