import os

import pytest
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication

import linxpad.services.icons as icons
from linxpad.ui.components import icon_utils

_app = QApplication.instance() or QApplication([])


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(icons, "_SEARCH_PATHS", [str(tmp_path)])

    def add(path, text=""):
        f = tmp_path / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return str(f)

    return add


def test_inherited_theme_beats_unrelated_theme(tree):
    tree("Child/index.theme", "[Icon Theme]\nInherits=Parent,hicolor\n")
    wanted = tree("Parent/apps/128/users.png")
    tree("HighContrast/256x256/apps/users.png")
    assert icons.IconResolver("Child").resolve("users") == wanted


def test_large_inherited_icon_beats_small_in_theme(tree):
    tree("Child/index.theme", "[Icon Theme]\nInherits=Parent\n")
    tree("Child/16x16/apps/a.png")
    wanted = tree("Parent/128x128@2x/apps/a.png")
    assert icons.IconResolver("Child").resolve("a") == wanted


def test_scaled_directory_sizes():
    assert icons.IconResolver._parse_size("/t/48@2x/a.png") == 96
    assert icons.IconResolver._parse_size("/t/256x256@2x/a.png") == 512


def test_resolve_cached_never_walks(tree, monkeypatch):
    resolver = icons.IconResolver("x")
    monkeypatch.setattr(os, "walk", lambda *a: pytest.fail("walked"))
    assert resolver.resolve_cached("a") is None


@pytest.mark.parametrize(
    "desktop,schema",
    [("X-Cinnamon", "org.cinnamon.desktop.interface"), ("MATE", "org.mate.interface")],
)
def test_desktop_own_theme_wins(tmp_path, monkeypatch, desktop, schema):
    kde = tmp_path / "kdeglobals"
    kde.write_text("[Icons]\nTheme=breeze\n")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    monkeypatch.setattr(icons, "_gsettings_theme", lambda s: "Mine" if s == schema else None)
    assert icons.detect_icon_theme(_kdeglobals=str(kde)) == "Mine"


def test_pixmap_has_device_resolution(tmp_path, monkeypatch):
    monkeypatch.setattr(icon_utils, "_device_ratio", lambda: 2.0)
    image = QImage(256, 256, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    path = str(tmp_path / "a.png")
    image.save(path)
    pix = icon_utils.make_pixmap(path, 64)
    assert (pix.width(), pix.devicePixelRatio()) == (128, 2.0)
    assert pix.deviceIndependentSize().width() == 64
