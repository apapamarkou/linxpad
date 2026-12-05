"""Property 4: Theme Detection Non-Overwrite.

**Validates: Requirements 2.2**
"""

import inspect
import os
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.services import icon_theme_detector as mod
from linxpad.services.icon_theme_detector import IconThemeDetector

DESKTOPS = {
    "KDE": "_query_kde_theme",
    "GNOME": "_query_gnome_theme",
    "XFCE": "_query_xfce_theme",
    "MATE": "_query_mate_theme",
    "X-Cinnamon": "_query_cinnamon_theme",
}

theme_names = st.from_regex(r"[A-Za-z][A-Za-z0-9_-]{0,20}", fullmatch=True)
desktop_env = st.one_of(
    st.sampled_from(list(DESKTOPS)),
    st.just(None),
    st.just(""),
    st.sampled_from(["LXQt", "Unknown", "i3"]),
)


@settings(max_examples=100, deadline=None)
@given(desktop=desktop_env, theme=theme_names)
def test_detected_theme_is_never_overwritten(desktop, theme):
    env = {k: v for k, v in os.environ.items() if k != "XDG_CURRENT_DESKTOP"}
    if desktop is not None:
        env["XDG_CURRENT_DESKTOP"] = desktop

    detector = IconThemeDetector()
    with (
        patch.dict(os.environ, env, clear=True),
        patch("PyQt6.QtGui.QIcon.setThemeName", create=True) as set_name,
        patch.object(IconThemeDetector, "_run", return_value=theme),
        patch.object(IconThemeDetector, "_query_kde_theme", return_value=theme),
    ):
        result = detector.detect_theme()
        again = detector.detect_theme()

    set_name.assert_not_called()
    assert result == again
    if desktop in DESKTOPS:
        assert result == theme
    else:
        assert result == mod.FALLBACK_THEME


def test_detector_has_no_hardcoded_breeze_override():
    assert "breeze" not in inspect.getsource(mod).lower()
