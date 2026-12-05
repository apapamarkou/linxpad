# Property 13: Hidden Field Filtering
# **Validates: Requirements 6.2**

import os
import tempfile
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.services.desktop import DesktopScanner
from linxpad.services.icons import IconResolver

_ident = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789-", min_size=1, max_size=12)
_name = st.text(
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
    min_size=1,
    max_size=16,
)


def _entry(name: str, exec_cmd: str, hidden: bool = False) -> str:
    extra = "Hidden=true\n" if hidden else ""
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_cmd}\n{extra}"


@settings(max_examples=50, deadline=None)
@given(
    hidden_id=_ident,
    hidden_name=_name,
    visible_ids=st.sets(_ident, max_size=3),
)
def test_hidden_true_desktop_file_excluded(hidden_id, hidden_name, visible_ids):
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, f"{hidden_id}.desktop"), "w", encoding="utf-8") as f:
            f.write(_entry(hidden_name, "hidden-exec", hidden=True))
        for other in visible_ids - {hidden_id}:
            with open(os.path.join(root, f"{other}.desktop"), "w", encoding="utf-8") as f:
                f.write(_entry(f"Vis-{other}", other))

        with patch("linxpad.services.desktop.application_dirs", return_value=[root]):
            results = DesktopScanner(IconResolver()).scan()

        assert all(r["exec"] != f"{hidden_id}.desktop" for r in results)
        assert len(results) == len(visible_ids - {hidden_id})
