# Property 14: TryExec Validation
# **Validates: Requirements 6.4**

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


def _entry(name: str, exec_cmd: str, try_exec: str | None = None) -> str:
    extra = f"TryExec={try_exec}\n" if try_exec else ""
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_cmd}\n{extra}"


@settings(max_examples=50, deadline=None)
@given(
    broken_id=_ident,
    broken_name=_name,
    missing_bin=_ident,
    visible_ids=st.sets(_ident, max_size=3),
)
def test_tryexec_missing_binary_excluded(broken_id, broken_name, missing_bin, visible_ids):
    missing = f"linxpad-nonexistent-{missing_bin}"
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, f"{broken_id}.desktop"), "w", encoding="utf-8") as f:
            f.write(_entry(broken_name, "broken-exec", try_exec=missing))
        for other in visible_ids - {broken_id}:
            with open(os.path.join(root, f"{other}.desktop"), "w", encoding="utf-8") as f:
                f.write(_entry(f"Vis-{other}", other))

        with patch("linxpad.services.desktop.application_dirs", return_value=[root]):
            results = DesktopScanner(IconResolver()).scan()

        assert all(r["exec"] != f"{broken_id}.desktop" for r in results)
        assert len(results) == len(visible_ids - {broken_id})
