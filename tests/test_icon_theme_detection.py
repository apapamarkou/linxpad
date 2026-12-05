"""Integration tests for desktop-environment icon theme detection.

**Validates: Requirements 2.1, 2.3, 2.5, 2.6, 2.7, 2.8, 2.9**
"""

import os
import subprocess
from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtGui import QIcon

from linxpad.services.icon_theme_detector import IconThemeDetector
from linxpad.ui.components.icon_utils import set_icon_theme


def _completed(stdout: str, returncode: int = 0):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr="")


def _detect(desktop, run_stdout="", env_extra=None):
    env = dict(env_extra or {})
    if desktop is not None:
        env["XDG_CURRENT_DESKTOP"] = desktop
    with (
        patch.dict(os.environ, env, clear=True),
        patch(
            "linxpad.services.icon_theme_detector.subprocess.run",
            return_value=_completed(run_stdout),
        ) as run,
    ):
        return IconThemeDetector().detect_theme(), run


@pytest.mark.parametrize(
    "desktop,schema",
    [
        ("GNOME", "org.gnome.desktop.interface"),
        ("MATE", "org.mate.interface"),
        ("X-Cinnamon", "org.cinnamon.desktop.interface"),
    ],
)
def test_gsettings_desktops_query_expected_schema(desktop, schema):
    theme, run = _detect(desktop, "'Papirus'\n")
    assert theme == "Papirus"
    run.assert_called_once()
    assert run.call_args.args[0] == ["gsettings", "get", schema, "icon-theme"]


def test_xfce_queries_xfconf():
    theme, run = _detect("XFCE", "elementary-xfce\n")
    assert theme == "elementary-xfce"
    assert run.call_args.args[0] == [
        "xfconf-query",
        "-c",
        "xsettings",
        "-p",
        "/Net/IconThemeName",
    ]


def test_kde_reads_kdeglobals(tmp_path):
    (tmp_path / "kdeglobals").write_text("[Icons]\nTheme=breeze-dark\n")
    theme, run = _detect("KDE", env_extra={"XDG_CONFIG_HOME": str(tmp_path)})
    assert theme == "breeze-dark"
    run.assert_not_called()


def test_kde_missing_kdeglobals_falls_back(tmp_path):
    theme, _ = _detect("KDE", env_extra={"XDG_CONFIG_HOME": str(tmp_path)})
    assert theme == "hicolor"


def test_fallback_when_desktop_unset():
    theme, run = _detect(None, "Papirus")
    assert theme == "hicolor"
    run.assert_not_called()


@pytest.mark.parametrize("desktop", ["", "LXQt", "i3", "Unknown"])
def test_fallback_for_unrecognized_desktop(desktop):
    theme, run = _detect(desktop, "Papirus")
    assert theme == "hicolor"
    run.assert_not_called()


@pytest.mark.parametrize("desktop", ["GNOME", "XFCE", "MATE", "X-Cinnamon"])
def test_fallback_when_command_missing(desktop):
    env = {"XDG_CURRENT_DESKTOP": desktop}
    with (
        patch.dict(os.environ, env, clear=True),
        patch(
            "linxpad.services.icon_theme_detector.subprocess.run",
            side_effect=FileNotFoundError,
        ),
    ):
        assert IconThemeDetector().detect_theme() == "hicolor"


def test_fallback_on_nonzero_exit():
    with (
        patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "GNOME"}, clear=True),
        patch(
            "linxpad.services.icon_theme_detector.subprocess.run",
            return_value=_completed("", 1),
        ),
    ):
        assert IconThemeDetector().detect_theme() == "hicolor"


@pytest.mark.parametrize("desktop", ["GNOME", "X-Cinnamon"])
def test_detected_theme_applied_to_qt(desktop):
    theme, _ = _detect(desktop, "'Papirus'")
    original = QIcon.themeName()
    try:
        set_icon_theme(theme)
        assert QIcon.themeName() == "Papirus"
    finally:
        QIcon.setThemeName(original)


def test_fallback_theme_applied_to_qt():
    theme, _ = _detect(None)
    original = QIcon.themeName()
    try:
        set_icon_theme(theme)
        assert QIcon.themeName() == "hicolor"
    finally:
        QIcon.setThemeName(original)


def test_set_icon_theme_calls_set_theme_name():
    with patch("linxpad.ui.components.icon_utils.QIcon") as qicon:
        qicon.setThemeName = MagicMock()
        set_icon_theme("breeze")
        qicon.setThemeName.assert_called_once_with("breeze")
