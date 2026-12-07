# Property 12: User Desktop File Priority
# **Validates: Requirements 6.1**

import os
import tempfile
from unittest.mock import patch

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from linxpad.services.desktop import DesktopScanner
from linxpad.services.icons import IconResolver

_ident = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789-", min_size=1, max_size=12)
_name = st.text(
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
    min_size=1,
    max_size=16,
)


def _entry(name: str, exec_cmd: str) -> str:
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_cmd}\n"


@settings(max_examples=50, deadline=None)
@given(
    app_id=_ident,
    user_name=_name,
    system_name=_name,
    extra_system_ids=st.sets(_ident, max_size=3),
)
def test_user_desktop_file_overrides_system(app_id, user_name, system_name, extra_system_ids):
    assume(user_name != system_name)
    fname = f"{app_id}.desktop"

    with tempfile.TemporaryDirectory() as root:
        user_dir = os.path.join(root, "user")
        system_dir = os.path.join(root, "system")
        os.makedirs(user_dir)
        os.makedirs(system_dir)

        with open(os.path.join(user_dir, fname), "w", encoding="utf-8") as f:
            f.write(_entry(user_name, "user-exec"))
        with open(os.path.join(system_dir, fname), "w", encoding="utf-8") as f:
            f.write(_entry(system_name, "system-exec"))
        for other in extra_system_ids - {app_id}:
            with open(os.path.join(system_dir, f"{other}.desktop"), "w", encoding="utf-8") as f:
                f.write(_entry(f"Sys-{other}", other))

        with patch(
            "linxpad.services.desktop.application_dirs", return_value=[user_dir, system_dir]
        ):
            results = DesktopScanner(IconResolver()).scan()

        matching = [r for r in results if r["exec"] == fname]
        assert len(matching) == 1
        assert matching[0]["name"] == user_name
        assert matching[0]["name"] != system_name
