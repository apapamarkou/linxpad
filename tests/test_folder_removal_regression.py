"""Regression: removing a folder member must not compact or shift main-grid pages."""

from linxpad.core.launcher_state import LauncherState
from linxpad.models import Application, Folder
from linxpad.services import DesktopScanner, IconResolver

PAGE = 4


class _FakeConfig:
    def __init__(self, apps, folders):
        self._apps, self._folders = apps, folders

    def load(self):
        return self._apps, self._folders

    def save(self, apps, folders):
        self._apps, self._folders = apps, folders
        return True

    def is_empty(self):
        return False


def _app(id_, sort_id, folder_id=None):
    return Application(
        id=id_, name=id_, exec=f"{id_}.desktop", sort_id=sort_id, folder_id=folder_id
    )


def test_folder_member_removal_on_page_2_leaves_pages_0_and_1_untouched():
    apps = {f"a{i}": _app(f"a{i}", i) for i in range(8)}  # pages 0 and 1 (sort_id 0-7)
    apps["a9"] = _app("a9", 9)  # page 2
    apps["m1"] = _app("m1", 0, folder_id="f")
    apps["m2"] = _app("m2", 0, folder_id="f")
    folders = {"f": Folder(id="f", name="f", app_ids=["m1", "m2"], sort_id=8)}  # page 2
    state = LauncherState(
        _FakeConfig(apps, folders),
        DesktopScanner(IconResolver()),
        IconResolver(),
        page_size=PAGE,
    )
    state.load()

    before_apps = {k: a.sort_id for k, a in state.apps.items() if a.folder_id is None}
    before_folders = {k: f.sort_id for k, f in state.folders.items()}

    found = [
        {"name": a.name, "exec": a.exec, "icon": None, "icon_name": None}
        for a in state.apps.values()
        if a.id != "m1"
    ]
    for _ in range(3):  # absence grace
        state.apply_scan_results(found)

    assert "m1" not in state.apps
    assert state.folders["f"].app_ids == ["m2"]
    assert {k: a.sort_id for k, a in state.apps.items() if a.folder_id is None} == before_apps
    assert {k: f.sort_id for k, f in state.folders.items()} == before_folders
    pages = state.get_main_items_by_page()
    assert len(pages) == 3
    assert [i["sortId"] for i in pages[0]] == [0, 1, 2, 3]
    assert [i["sortId"] for i in pages[1]] == [4, 5, 6, 7]
