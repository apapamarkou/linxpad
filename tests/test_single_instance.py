"""Tests for the SingleInstance socket manager (Requirements 13.6, 8.1-8.5)."""

import os
import shutil
import socket
import tempfile
import time
from unittest.mock import MagicMock, patch

import pytest

from linxpad.utils import single_instance as si
from linxpad.utils.single_instance import SingleInstance, SingleInstanceError


@pytest.fixture
def sock_path(monkeypatch):
    d = tempfile.mkdtemp(prefix="lxp")
    path = os.path.join(d, "t.sock")
    monkeypatch.setattr(si, "_SOCKET_PATH", path)
    yield path
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def instances():
    created = []

    def make():
        inst = SingleInstance()
        created.append(inst)
        return inst

    yield make
    for inst in created:
        inst._stop.set()
        if inst._server:
            inst._server.close()


def test_timeout_constant():
    assert si._SOCKET_TIMEOUT == 5.0


def test_first_instance_is_primary(sock_path, instances):
    inst = instances()
    assert inst.is_primary() is True
    assert os.path.exists(sock_path)
    assert inst._server.gettimeout() == 5.0


def test_second_instance_detects_primary(sock_path, instances):
    first, second = instances(), instances()
    assert first.is_primary()
    assert second.is_primary() is False
    assert second._server is None


def test_stale_socket_is_replaced(sock_path, instances):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(sock_path)
    s.close()  # file remains, nobody listening
    assert instances().is_primary() is True


def test_timeout_does_not_steal_socket(sock_path, instances):
    open(sock_path, "w").close()
    fake = MagicMock()
    fake.connect.side_effect = TimeoutError
    with patch.object(si.socket, "socket", return_value=fake):
        assert instances().is_primary() is False
    assert os.path.exists(sock_path)
    fake.close.assert_called()


def test_connect_uses_timeout(sock_path, instances):
    open(sock_path, "w").close()
    fake = MagicMock()
    with patch.object(si.socket, "socket", return_value=fake):
        instances().is_primary()
    fake.settimeout.assert_called_with(5.0)


def test_bind_failure_fails_secure(sock_path, instances):
    inst = instances()
    with patch.object(si.socket, "socket") as ctor:
        ctor.return_value.bind.side_effect = PermissionError(13, "denied")
        with pytest.raises(SingleInstanceError):
            inst.is_primary()
    assert inst._server is None


def test_send_message_without_socket(sock_path, instances):
    assert instances().send_message(b"show") is False


def test_send_message_refused(sock_path, instances):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(sock_path)
    s.close()
    assert instances().send_message(b"show") is False


def test_send_message_timeout(sock_path, instances):
    open(sock_path, "w").close()
    fake = MagicMock()
    fake.connect.side_effect = TimeoutError
    with patch.object(si.socket, "socket", return_value=fake):
        assert instances().send_message(b"show") is False


@pytest.mark.parametrize("msg,slot", [(b"show", "_emit_show"), (b"rescan", "_emit_rescan")])
def test_message_roundtrip(sock_path, instances, msg, slot):
    primary, other = instances(), instances()
    assert primary.is_primary()
    primary._invoke = MagicMock()
    primary.start_listening()
    assert other.send_message(msg) is True
    deadline = time.time() + 3
    while not primary._invoke.called and time.time() < deadline:
        time.sleep(0.02)
    primary._invoke.assert_called_once_with(slot)


def test_unknown_message_ignored(sock_path, instances):
    primary, other = instances(), instances()
    primary.is_primary()
    primary._invoke = MagicMock()
    other.send_message(b"junk")
    primary._on_connection()
    primary._invoke.assert_not_called()


def test_on_connection_timeout_and_oserror(sock_path, instances):
    inst = instances()
    inst._server = MagicMock()
    inst._server.accept.side_effect = TimeoutError
    inst._on_connection()
    inst._server.accept.side_effect = OSError
    inst._on_connection()


def test_start_listening_guards(sock_path, instances):
    inst = instances()
    inst.start_listening()  # no server
    assert inst._thread is None
    inst.is_primary()
    inst.start_listening()
    t = inst._thread
    inst.start_listening()  # already running
    assert inst._thread is t
    assert t.daemon


def test_serve_survives_exception_and_stops(instances):
    inst = instances()
    server = MagicMock()
    server.fileno.side_effect = [0, -1]
    inst._server = server
    inst._on_connection = MagicMock(side_effect=[RuntimeError("x"), None])
    inst._serve()
    assert inst._on_connection.call_count == 2


def test_serve_exits_without_server(instances):
    inst = instances()
    inst._server = None
    inst._serve()


def test_emit_slots(instances):
    inst = instances()
    shown, rescanned = MagicMock(), MagicMock()
    inst.show_requested.connect(shown)
    inst.rescan_requested.connect(rescanned)
    inst._emit_show()
    inst._emit_rescan()
    shown.assert_called_once()
    rescanned.assert_called_once()


def test_invoke_queues_method(instances):
    inst = instances()
    with patch.object(si.QMetaObject, "invokeMethod") as inv:
        inst._invoke("_emit_show")
    assert inv.call_args.args[:2] == (inst, "_emit_show")


def test_cleanup_removes_socket_and_stops(sock_path, instances):
    inst = instances()
    inst.is_primary()
    inst.start_listening()
    inst.cleanup()
    assert inst._stop.is_set()
    assert inst._thread is None
    assert not os.path.exists(sock_path)
    assert inst._server.fileno() == -1


def test_cleanup_without_socket(sock_path, instances):
    instances().cleanup()


# --- _ensure_socket_dir (Requirements 3.1, 3.2, 3.3) ---


def _mode(path) -> int:
    return os.stat(path).st_mode & 0o777


def test_missing_socket_dir_created_0700_before_bind(tmp_path, monkeypatch, instances):
    d = tmp_path / "run" / "linxpad"
    monkeypatch.setattr(si, "_SOCKET_PATH", str(d / "t.sock"))
    assert not d.exists()
    inst = instances()
    assert inst.is_primary() is True
    assert d.is_dir()
    assert _mode(d) == 0o700
    assert os.path.exists(d / "t.sock")


def test_uncreatable_socket_dir_raises_with_path(tmp_path, monkeypatch, instances):
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    d = blocker / "sub"
    monkeypatch.setattr(si, "_SOCKET_PATH", str(d / "t.sock"))
    inst = instances()
    with pytest.raises(SingleInstanceError, match=str(d)):
        inst.is_primary()
    assert inst._server is None


def test_existing_socket_dir_mode_unchanged(tmp_path, monkeypatch):
    d = tmp_path / "existing"
    d.mkdir()
    os.chmod(d, 0o755)
    monkeypatch.setattr(si, "_SOCKET_PATH", str(d / "t.sock"))
    si._ensure_socket_dir()
    assert _mode(d) == 0o755
