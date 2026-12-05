"""Integration test: uninstalled app removal persists across restart.

**Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.8**
"""

from linxpad.core.launcher_state import LauncherState
from linxpad.services import ConfigService, DesktopScanner, IconResolver

DESKTOP = """[Desktop Entry]
Type=Application
Name=Temp App
Exec=tempapp
"""


def _launcher(config_path, apps_dir):
    icons = IconResolver()
    scanner = DesktopScanner(icons)
    state = LauncherState(ConfigService(str(config_path)), scanner, icons)
    state.load()
    return state, lambda: scanner._scan_dirs([str(apps_dir)])


def test_uninstalled_app_removed_after_three_scans_and_persists(tmp_path):
    apps_dir = tmp_path / "applications"
    apps_dir.mkdir()
    config_path = tmp_path / "cfg" / "apps.json"
    desktop_file = apps_dir / "tempapp.desktop"
    desktop_file.write_text(DESKTOP, encoding="utf-8")

    state, scan = _launcher(config_path, apps_dir)
    assert state.apply_scan_results(scan())
    assert [a.name for a in state.apps.values()] == ["Temp App"]

    desktop_file.unlink()

    state.apply_scan_results(scan())
    state.apply_scan_results(scan())
    assert [a.scan_counter for a in state.apps.values()] == [2]

    # Counter persisted mid-way (restart before threshold keeps the app)
    mid, mid_scan = _launcher(config_path, apps_dir)
    assert len(mid.apps) == 1
    assert next(iter(mid.apps.values())).scan_counter == 2

    assert mid.apply_scan_results(mid_scan())
    assert not mid.apps

    restarted, _ = _launcher(config_path, apps_dir)
    assert not restarted.apps
