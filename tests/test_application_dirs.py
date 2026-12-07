import os
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.services import desktop, desktop_watcher
from linxpad.services.desktop import application_dirs

_seg = st.text(alphabet="abcxyz_-.", min_size=1, max_size=5)
_abs = st.lists(_seg, min_size=1, max_size=3).map(lambda p: "/" + "/".join(p))
_rel = st.lists(_seg, min_size=1, max_size=3).map("/".join)
_flatpak_snap_abs = st.sampled_from(
    ["/var/lib/flatpak/exports/share", "/var/lib/snapd/desktop", "/usr/share", "/usr/local/share"]
)
_entry = st.one_of(_abs, _rel, st.just(""), _flatpak_snap_abs)

_data_home = st.one_of(st.none(), st.just(""), _rel, _abs)
_data_dirs = st.one_of(
    st.none(),
    st.just(""),
    st.lists(_entry, max_size=6).map(":".join),
    st.lists(_abs, min_size=1, max_size=3).flatmap(
        lambda xs: st.just(":".join(xs + xs))  # repeated entries
    ),
)


def _dedupe(items):
    out = []
    for i in items:
        if i not in out:
            out.append(i)
    return out


# Feature: linxpad-review-fixes-round-2, Property 3: Application directory resolution invariants
# **Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5**
@settings(max_examples=200)
@given(data_home=_data_home, data_dirs=_data_dirs)
def test_application_dirs_invariants(data_home, data_dirs):
    env = {}
    if data_home is not None:
        env["XDG_DATA_HOME"] = data_home
    if data_dirs is not None:
        env["XDG_DATA_DIRS"] = data_dirs

    result = application_dirs(env)
    home = os.path.expanduser("~")

    assert all(os.path.isabs(p) for p in result)
    assert len(result) == len(set(result))

    base = (
        data_home
        if data_home and os.path.isabs(data_home)
        else os.path.join(home, ".local", "share")
    )
    first = os.path.join(base, "applications")
    assert result[0] == first

    raw = data_dirs if data_dirs else "/usr/local/share:/usr/share"
    abs_dirs = [os.path.join(d, "applications") for d in raw.split(":") if d and os.path.isabs(d)]
    expected_mid = [d for d in _dedupe([first] + abs_dirs)]
    assert result[: len(expected_mid)] == expected_mid

    extras = [
        os.path.join(home, ".local/share/flatpak/exports/share/applications"),
        "/var/lib/flatpak/exports/share/applications",
        "/var/lib/snapd/desktop/applications",
    ]
    for e in extras:
        assert e in result
    # Flatpak/Snap dirs not already listed come after all XDG entries
    new_extras = [e for e in extras if e not in expected_mid]
    assert result[len(expected_mid) :] == new_extras


def test_scanner_calls_application_dirs():
    with patch.object(desktop, "application_dirs", return_value=[]) as m:
        desktop.DesktopScanner().scan()
    m.assert_called_once()


def test_watcher_calls_application_dirs():
    with (
        patch.object(desktop_watcher, "application_dirs", return_value=[]) as m,
        patch.object(desktop_watcher, "Observer"),
    ):
        w = desktop_watcher.DesktopWatcher(lambda: None)
        w.start()
    m.assert_called_once()
