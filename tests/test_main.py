"""Tests for linxpad.main initialization (Requirement 13.9)."""

import sys
from unittest.mock import MagicMock

import pytest

from linxpad import main as m
from linxpad.utils.single_instance import SingleInstanceError

NAMES = [
    "SingleInstance",
    "detect_icon_theme",
    "QApplication",
    "set_icon_theme",
    "IconResolver",
    "ApplicationLauncher",
    "QMessageBox",
    "DesktopScanner",
    "ConfigService",
    "UISettings",
    "LauncherState",
    "ScannerWorker",
    "LauncherWindow",
    "DesktopWatcher",
    "QTimer",
]


@pytest.fixture
def env(monkeypatch):
    mocks = {n: MagicMock(name=n) for n in NAMES}
    for n, mk in mocks.items():
        monkeypatch.setattr(m, n, mk)
    mocks["SingleInstance"].return_value.is_primary.return_value = True
    mocks["ApplicationLauncher"].check_dependencies.return_value = (True, "")
    mocks["ConfigService"].return_value.last_load_error = None
    mocks["ConfigService"].return_value.corrupt_backup_path = None
    mocks["ConfigService"].return_value._save_blocked = False
    mocks["UISettings"].return_value.cols = 7
    mocks["UISettings"].return_value.rows = 5
    mocks["LauncherState"].return_value.is_first_run.return_value = False
    mocks["QApplication"].return_value.exec.return_value = 0
    monkeypatch.setattr(sys, "argv", ["linxpad"])
    return mocks


def test_initialization_order(env):
    order = []
    env["SingleInstance"].return_value.is_primary.side_effect = (
        lambda: order.append("instance") or True
    )
    env["detect_icon_theme"].side_effect = lambda: order.append("theme") or "t"
    env["QApplication"].side_effect = lambda *a: (
        order.append("qapp") or env["QApplication"].return_value
    )
    with pytest.raises(SystemExit) as e:
        m.main()
    assert e.value.code == 0
    assert order == ["instance", "theme", "qapp"]
    env["set_icon_theme"].assert_called_once_with("t")
    env["LauncherState"].assert_called_once()
    assert env["LauncherState"].call_args.kwargs["page_size"] == 35
    env["LauncherWindow"].return_value.show.assert_called_once()
    env["DesktopWatcher"].return_value.start.assert_called_once()


def test_secondary_instance_exits_before_slow_work(env):
    env["SingleInstance"].return_value.is_primary.return_value = False
    with pytest.raises(SystemExit) as e:
        m.main()
    assert e.value.code == 0
    env["detect_icon_theme"].assert_not_called()
    env["QApplication"].assert_not_called()


def test_single_instance_error_exits_1(env):
    env["SingleInstance"].return_value.is_primary.side_effect = SingleInstanceError("x")
    with pytest.raises(SystemExit) as e:
        m.main()
    assert e.value.code == 1
    env["QApplication"].assert_not_called()


def test_dependencies_checked_on_startup(env):
    with pytest.raises(SystemExit):
        m.main()
    env["ApplicationLauncher"].check_dependencies.assert_called_once()
    env["QMessageBox"].warning.assert_not_called()


def test_missing_dependency_warns_but_continues(env):
    env["ApplicationLauncher"].check_dependencies.return_value = (False, "gtk-launch missing")
    with pytest.raises(SystemExit):
        m.main()
    env["QMessageBox"].warning.assert_called_once()
    assert "gtk-launch missing" in env["QMessageBox"].warning.call_args.args[2]
    env["LauncherWindow"].return_value.show.assert_called_once()


def test_migration_error_warns_but_continues(env):
    env["ConfigService"].return_value.last_load_error = "boom"
    with pytest.raises(SystemExit):
        m.main()
    env["QMessageBox"].warning.assert_called_once()
    assert "boom" in env["QMessageBox"].warning.call_args.args[2]
    env["LauncherWindow"].return_value.show.assert_called_once()


def test_first_run_does_not_scan_before_window(env):
    env["LauncherState"].return_value.is_first_run.return_value = True
    with pytest.raises(SystemExit):
        m.main()
    env["DesktopScanner"].return_value.scan.assert_not_called()
    env["LauncherWindow"].return_value.show.assert_called_once()


def test_signals_and_cleanup_connected(env):
    with pytest.raises(SystemExit):
        m.main()
    inst = env["SingleInstance"].return_value
    win = env["LauncherWindow"].return_value
    inst.show_requested.connect.assert_called_once_with(win.show_window)
    inst.rescan_requested.connect.assert_called_once_with(win.trigger_rescan)
    app = env["QApplication"].return_value
    assert app.aboutToQuit.connect.call_count == 2
    inst.start_listening.assert_called_once()


def test_watcher_callback_schedules_rescan(env):
    with pytest.raises(SystemExit):
        m.main()
    cb = env["DesktopWatcher"].call_args.kwargs["on_changed"]
    cb()
    env["QTimer"].singleShot.assert_called_once_with(
        0, env["LauncherWindow"].return_value.trigger_rescan
    )


def test_rescan_flag_skips_gui(env, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["linxpad", "--rescan"])
    env["LauncherState"].return_value.apply_scan_results.return_value = True
    m.main()
    env["QApplication"].assert_not_called()
    env["SingleInstance"].return_value.send_message.assert_called_once_with(b"rescan")


def test_rescan_without_changes_sends_nothing(env):
    env["LauncherState"].return_value.apply_scan_results.return_value = False
    m._rescan()
    env["SingleInstance"].return_value.send_message.assert_not_called()


def test_startup_message_with_backup(env):
    cfg = env["ConfigService"].return_value
    cfg.corrupt_backup_path = "/tmp/apps.json.corrupt-1"
    cfg.last_load_error = "applications:x: bad"
    with pytest.raises(SystemExit):
        m.main()
    text = env["QMessageBox"].warning.call_args.args[2]
    assert "/tmp/apps.json.corrupt-1" in text
    assert "previous data was kept" in text


def test_startup_message_without_backup(env):
    env["ConfigService"].return_value.last_load_error = "applications:x: bad"
    with pytest.raises(SystemExit):
        m.main()
    text = env["QMessageBox"].warning.call_args.args[2]
    assert "applications:x: bad" in text
    assert "kept" not in text
