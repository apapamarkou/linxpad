"""Property 15: Icon Resolution Caching.

**Validates: Requirements 7.1**
"""

import os
import tempfile
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

import linxpad.services.icons as icons_module
from linxpad.services.icons import IconResolver

_icon_names = st.text(
    alphabet=st.characters(whitelist_categories=("Ll", "Nd"), whitelist_characters="-_"),
    min_size=1,
    max_size=24,
).filter(lambda s: s.strip("-_") != "")


@settings(max_examples=30, deadline=None)
@given(
    icon_name=_icon_names,
    size=st.sampled_from([0, 16, 32, 48, 64]),
    theme=st.sampled_from(["breeze", "papirus", "hicolor"]),
    exists=st.booleans(),
)
def test_second_resolution_does_not_walk_filesystem(icon_name, size, theme, exists):
    """**Validates: Requirements 7.1**"""
    with tempfile.TemporaryDirectory() as tmp:
        if exists:
            path = os.path.join(tmp, theme, "apps", "48x48", f"{icon_name}.svg")
            os.makedirs(os.path.dirname(path))
            with open(path, "w") as fh:
                fh.write("<svg/>")

        walks: list[str] = []
        real_walk = os.walk

        def counting_walk(p, *a, **kw):
            walks.append(p)
            yield from real_walk(p, *a, **kw)

        original = icons_module._SEARCH_PATHS
        icons_module._SEARCH_PATHS = [tmp]
        try:
            resolver = IconResolver(detected_theme=theme)
            with patch("linxpad.services.icons.os.walk", side_effect=counting_walk):
                first = resolver.resolve(icon_name, size)
                after_first = len(walks)
                second = resolver.resolve(icon_name, size)
                after_second = len(walks)
        finally:
            icons_module._SEARCH_PATHS = original

        assert after_first >= 1
        assert after_second == after_first
        assert first == second
