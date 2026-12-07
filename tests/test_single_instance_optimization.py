"""Unit tests for single-instance startup ordering and socket timeouts.

Validates: Requirements 8.1, 8.8
"""

from unittest.mock import MagicMock, patch

import pytest

from linxpad import main as main_mod
from linxpad.utils import single_instance as si_mod
from linxpad.utils.single_instance import SingleInstance


def _patch_main(manager, primary):
    """Patch slow collaborators in linxpad.main, recording calls on `manager`."""
    instance = MagicMock()
    instance.is_primary.side_effect = lambda: (manager.is_primary(), primary)[1]
    names = {
        "SingleInstance": MagicMock(side_effect=lambda: (manager.SingleInstance(), instance)[1]),
        "detect_icon_theme": MagicMock(
            side_effect=lambda *a, **k: (manager.detect_icon_theme(), "theme")[1]
        ),
        "QApplication": MagicMock(
            side_effect=lambda *a, **k: (manager.QApplication(), MagicMock())[1]
        ),
        "set_icon_theme": MagicMock(),
        "IconResolver": MagicMock(),
        "ApplicationLauncher": MagicMock(),
        "DesktopScanner": MagicMock(),
        "ConfigService": MagicMock(last_migration_error=None),
        "UISettings": MagicMock(),
        "LauncherState": MagicMock(),
        "ScannerWorker": MagicMock(),
        "LauncherWindow": MagicMock(),
        "DesktopWatcher": MagicMock(),
        "QMessageBox": MagicMock(),
        "QTimer": MagicMock(),
    }
    names["ApplicationLauncher"].check_dependencies.return_value = (True, "")
    names["UISettings"].return_value.cols = 1
    names["UISettings"].return_value.rows = 1
    names["LauncherState"].return_value.is_first_run.return_value = False
    patchers = [patch.object(main_mod, n, m) for n, m in names.items()]
    return patchers, names


def _run_main(primary):
    manager = MagicMock()
    patchers, names = _patch_main(manager, primary)
    for p in patchers:
        p.start()
    try:
        with patch.object(main_mod.sys, "argv", ["linxpad"]), pytest.raises(SystemExit):
            main_mod.main()
    finally:
        for p in patchers:
            p.stop()
    return manager, names


def test_instance_check_precedes_gsettings_and_qapplication():
    manager, _ = _run_main(primary=True)
    calls = [c[0] for c in manager.method_calls]
    assert calls.index("is_primary") < calls.index("detect_icon_theme")
    assert calls.index("is_primary") < calls.index("QApplication")


def test_secondary_instance_skips_slow_operations():
    _, names = _run_main(primary=False)
    names["detect_icon_theme"].assert_not_called()
    names["QApplication"].assert_not_called()
    names["IconResolver"].assert_not_called()


def _fake_socket_factory(sock):
    return MagicMock(return_value=sock)


def test_timeout_constant_is_five_seconds():
    assert si_mod._SOCKET_TIMEOUT == 5.0


def test_is_primary_returns_false_on_connect_timeout(tmp_path):
    sock = MagicMock()
    sock.connect.side_effect = TimeoutError
    with (
        patch.object(si_mod, "_SOCKET_PATH", str(tmp_path / "x.sock")),
        patch.object(si_mod.os.path, "exists", return_value=True),
        patch.object(si_mod.socket, "socket", _fake_socket_factory(sock)),
    ):
        assert SingleInstance().is_primary() is False
    sock.settimeout.assert_called_with(5.0)
    sock.close.assert_called()


def test_send_message_returns_false_on_timeout(tmp_path):
    sock = MagicMock()
    sock.sendall.side_effect = TimeoutError
    with (
        patch.object(si_mod, "_SOCKET_PATH", str(tmp_path / "x.sock")),
        patch.object(si_mod.os.path, "exists", return_value=True),
        patch.object(si_mod.socket, "socket", _fake_socket_factory(sock)),
    ):
        assert SingleInstance().send_message(b"show") is False
    sock.settimeout.assert_called_with(5.0)
    sock.close.assert_called()


def test_server_socket_gets_timeout_on_bind(tmp_path):
    path = str(tmp_path / "linxpad.sock")
    with patch.object(si_mod, "_SOCKET_PATH", path):
        inst = SingleInstance()
        try:
            assert inst.is_primary() is True
            assert inst._server.gettimeout() == 5.0
        finally:
            inst.cleanup()


def test_on_connection_timeout_does_not_hang_or_raise():
    inst = SingleInstance()
    conn = MagicMock()
    conn.recv.side_effect = TimeoutError
    inst._server = MagicMock()
    inst._server.accept.return_value = (conn, None)
    emitted = []
    inst.show_requested.connect(lambda: emitted.append(1))
    inst._on_connection()
    conn.settimeout.assert_called_with(5.0)
    conn.close.assert_called_once()
    assert emitted == []


def test_bind_failure_fails_secure(tmp_path, caplog):
    import pytest

    path = str(tmp_path / ("d" * 120) / "linxpad.sock")
    with patch.object(si_mod, "_SOCKET_PATH", path), caplog.at_level("ERROR"):
        with pytest.raises(si_mod.SingleInstanceError):
            SingleInstance().is_primary()
    assert "Failed to bind" in caplog.text
