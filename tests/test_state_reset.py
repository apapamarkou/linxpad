"""Property 17: State Reset on Hide with Setting."""

import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from PyQt6.QtCore import QObject, pyqtSignal

from linxpad.core.launcher_state import LauncherState
from linxpad.models import Application, Folder
from linxpad.services import DesktopScanner, IconResolver
from linxpad.services.settings import UISettings
from linxpad.ui.window import LauncherWindow


class _FakeConfig:
    def __init__(self, apps, folders):
        self._apps, self._folders = apps, folders

    def load(self):
        return self._apps, self._folders

    def save(self, apps, folders):
        self._apps, self._folders = apps, folders
        return True

    def is_empty(self):
        return not self._apps and not self._folders


class _StubWorker(QObject):
    results_ready = pyqtSignal(list)

    def start(self):
        pass

    def isRunning(self):
        return False


def _make_window(tmp, keep):
    apps = {
        "a1": Application(id="a1", name="Alpha", exec="a1.desktop", sort_id=0, folder_id="f1"),
        "a2": Application(id="a2", name="Beta", exec="a2.desktop", sort_id=1, folder_id="f1"),
        "a3": Application(id="a3", name="Gamma", exec="a3.desktop", sort_id=2),
    }
    folders = {"f1": Folder(id="f1", name="Folder", app_ids=["a1", "a2"], sort_id=3)}
    state = LauncherState(
        _FakeConfig(apps, folders), DesktopScanner(IconResolver()), IconResolver()
    )
    state.load()
    path = os.path.join(tmp, "settings.conf")
    with open(path, "w") as f:
        f.write(f"keep-previous-state={'yes' if keep else 'no'}\n")
    return LauncherWindow(state, _StubWorker(), UISettings(path))


@settings(
    max_examples=15,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(query=st.text(alphabet="abcdefg", min_size=1, max_size=8))
def test_pbt_state_reset_on_hide_with_setting(query):
    """**Property 17: State Reset on Hide with Setting**
    **Validates: Requirements 9.1, 9.2, 9.3, 9.4, 9.5**
    """
    with tempfile.TemporaryDirectory() as tmp:
        win = _make_window(tmp, keep=False)
        assert not win._settings.keep_previous_state

        win._on_grid_item_clicked("f1", "folder")
        win._search.setText(query)
        win._on_search(query)
        assert win._nav.in_folder is True
        assert win._search.text() == query

        win.hide()
        win.reset_view_state()
        win.show_window()

        assert win._nav.in_folder is False
        assert win._nav.folder_id is None
        assert win._search.text() == ""
        assert win._pages.currentIndex() == 0
        assert win._static_title.text() == "Applications"
        assert not win._search_timer.isActive()
        win.close()
