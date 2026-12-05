"""Performance tests for the multi-level icon cache.

Validates: Requirements 7.1, 7.3, 7.5
"""

import os
import time

import pytest
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication

import linxpad.services.icons as icons_module
from linxpad.services.icons import IconResolver

N_ICONS = 600


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def icon_tree(qapp, tmp_path_factory):
    """Create N_ICONS real 64x64 PNGs in a theme-like directory tree."""
    root = tmp_path_factory.mktemp("icons")
    d = root / "hicolor" / "64x64" / "apps"
    d.mkdir(parents=True)
    img = QImage(64, 64, QImage.Format.Format_ARGB32)
    img.fill(QColor("red"))
    paths = []
    for i in range(N_ICONS):
        p = d / f"icon{i}.png"
        assert img.save(str(p))
        paths.append(str(p))
    return str(root), paths


@pytest.fixture
def resolver(icon_tree):
    original = icons_module._SEARCH_PATHS
    icons_module._SEARCH_PATHS = [icon_tree[0]]
    try:
        yield IconResolver()
    finally:
        icons_module._SEARCH_PATHS = original


def _time(fn, repeat=1):
    start = time.perf_counter()
    for _ in range(repeat):
        fn()
    return (time.perf_counter() - start) / repeat


def test_warm_path_resolution_at_least_10x_faster(resolver):
    cold = _time(lambda: resolver.resolve("icon0", 64))
    assert resolver.resolve("icon0", 64) is not None
    warm = _time(lambda: resolver.resolve("icon0", 64), repeat=200)
    assert warm * 10 <= cold, f"cold={cold:.6f}s warm={warm:.6f}s"


def test_warm_pixmap_at_least_10x_faster_and_same_object(resolver, icon_tree):
    path = icon_tree[1][0]
    cold = _time(lambda: resolver.get_pixmap(path, 48))
    first = resolver.get_pixmap(path, 48)
    warm = _time(lambda: resolver.get_pixmap(path, 48), repeat=200)
    assert warm * 10 <= cold, f"cold={cold:.6f}s warm={warm:.6f}s"
    assert resolver.get_pixmap(path, 48) is first


def test_pixmap_not_recreated_on_hit(resolver, icon_tree):
    path = icon_tree[1][1]
    pixmaps = [resolver.get_pixmap(path, 32) for _ in range(5)]
    assert all(p is pixmaps[0] for p in pixmaps)
    assert resolver.cache_stats()["entries"] == 1


def test_lru_eviction_with_500_plus_pixmaps(resolver, icon_tree):
    paths = icon_tree[1]
    assert len(paths) > resolver.MAX_CACHE_ENTRIES
    first = resolver.get_pixmap(paths[0], 16)
    for p in paths[1:]:
        assert resolver.get_pixmap(p, 16) is not None
    stats = resolver.cache_stats()
    assert stats["entries"] <= resolver.MAX_CACHE_ENTRIES
    assert stats["evictions"] >= len(paths) - resolver.MAX_CACHE_ENTRIES
    # Oldest entry was evicted: re-fetching creates a new object (a miss).
    misses = stats["misses"]
    again = resolver.get_pixmap(paths[0], 16)
    assert again is not first
    assert resolver.cache_stats()["misses"] == misses + 1
    # Most recent entry is still cached.
    recent = resolver.get_pixmap(paths[-1], 16)
    assert resolver.get_pixmap(paths[-1], 16) is recent


def test_lru_recently_used_survives_eviction(resolver, icon_tree):
    paths = icon_tree[1]
    keep = resolver.get_pixmap(paths[0], 16)
    for p in paths[1:]:
        resolver.get_pixmap(p, 16)
        assert resolver.get_pixmap(paths[0], 16) is keep  # keep touching it


def test_path_cache_bounded_with_500_plus_icons(resolver):
    for i in range(N_ICONS):
        assert resolver.resolve(f"icon{i}", 64) is not None
    stats = resolver.cache_stats()
    assert stats["path_entries"] <= resolver.MAX_CACHE_ENTRIES
    assert stats["evictions"] >= N_ICONS - resolver.MAX_CACHE_ENTRIES


def test_stats_track_hits_and_misses(resolver, icon_tree):
    paths = icon_tree[1][:10]
    for p in paths:
        resolver.get_pixmap(p, 24)
    for _ in range(3):
        for p in paths:
            resolver.get_pixmap(p, 24)
    stats = resolver.cache_stats()
    assert stats["misses"] == 10
    assert stats["hits"] == 30
    assert stats["hit_rate"] == pytest.approx(75.0)
    assert stats["miss_rate"] == pytest.approx(25.0)
    assert stats["entries"] == 10
    assert stats["current_size_bytes"] == 10 * 24 * 24 * 4


def test_stats_track_path_resolution_and_clear(resolver):
    resolver.resolve("icon1", 64)
    resolver.resolve("icon1", 64)
    stats = resolver.cache_stats()
    assert (stats["misses"], stats["hits"]) == (1, 1)
    resolver.clear_cache()
    assert resolver.cache_stats()["path_entries"] == 0
    assert resolver.cache_stats()["current_size_bytes"] == 0
    assert os.path.exists(resolver.resolve("icon1", 64))


# ── Task 19.6: cold vs warm load time and hit ratio ──────────────────────────
# Validates: Requirements 7.1, 7.8, 7.9

WORKING_SET = 100


def _load_all(resolver, paths):
    for p in paths:
        assert resolver.get_pixmap(p, 32) is not None


def test_cold_and_warm_load_time(resolver, icon_tree, capsys):
    paths = icon_tree[1][:WORKING_SET]
    cold = _time(lambda: _load_all(resolver, paths))
    warm = _time(lambda: _load_all(resolver, paths))
    with capsys.disabled():
        print(
            f"\n[icon-perf] cold={cold * 1000:.2f}ms warm={warm * 1000:.2f}ms "
            f"({WORKING_SET} icons)"
        )
    assert warm < 0.1, f"warm load {warm * 1000:.2f}ms >= 100ms"
    assert warm < cold


def test_cache_hit_ratio_above_95_percent(resolver, icon_tree, capsys):
    paths = icon_tree[1][:WORKING_SET]
    _load_all(resolver, paths)  # cold pass: all misses
    for _ in range(30):  # typical repeated use
        _load_all(resolver, paths)
    stats = resolver.cache_stats()
    with capsys.disabled():
        print(f"\n[icon-perf] hit_rate={stats['hit_rate']:.2f}% {stats}")
    assert stats["misses"] == WORKING_SET
    assert stats["hit_rate"] > 95.0
