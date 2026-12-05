#  _     _                            _
# | |   (_)_ __ __  ___ __   __ _  __| |
# | |   | | '_ \\ \/ / '_ \ / _` |/ _` |
# | |___| | | | |>  <| |_) | (_| | (_| |
# |_____|_|_| |_/_/\_\ .__/ \__,_|\__,_|
#                    |_|
#
# Author: Andrianos Papamarkou
# Licence: GPL3
# https://github.com/apapamarkou/linxpad
# https://apapamarkou.github.io/linxpad/

"""
Single-instance manager using a Unix domain socket.

First instance: binds the socket and listens for show signals.
Subsequent instances: connect to the socket, send "show", then exit.
"""

import logging
import os
import socket
import threading

from PyQt6.QtCore import QMetaObject, QObject, Qt, pyqtSignal, pyqtSlot

logger = logging.getLogger(__name__)

_SOCKET_TIMEOUT = 5.0

_SOCKET_PATH = os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", os.path.expanduser("~/.config/linxpad")),
    "linxpad.sock",
)


class SingleInstanceError(RuntimeError):
    """Raised when the single-instance socket cannot be bound (fail secure)."""


def _ensure_socket_dir() -> None:
    """Create the socket's parent directory (mode 0o700) if missing."""
    d = os.path.dirname(_SOCKET_PATH)
    if os.path.isdir(d):
        return
    try:
        os.makedirs(d, mode=0o700, exist_ok=True)
    except OSError as exc:
        raise SingleInstanceError(f"Cannot create {d}: {exc}") from exc


class SingleInstance(QObject):
    show_requested = pyqtSignal()  # emitted when another instance asks to show
    rescan_requested = pyqtSignal()  # emitted when another instance asks to rescan

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def is_primary(self) -> bool:
        """Try to become the primary instance. Returns True if we are primary."""
        _ensure_socket_dir()
        # Clean up stale socket
        if os.path.exists(_SOCKET_PATH):
            try:
                # Try connecting — if it succeeds, another instance is running
                test = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                test.settimeout(_SOCKET_TIMEOUT)
                try:
                    test.connect(_SOCKET_PATH)
                    test.sendall(b"show")
                finally:
                    test.close()
                return False  # another instance is running
            except TimeoutError:
                logger.warning("Timed out connecting to existing instance socket")
                return False  # socket is live but unresponsive; do not steal it
            except OSError:
                try:
                    os.unlink(_SOCKET_PATH)
                except OSError:
                    pass

        # Bind as primary
        try:
            self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self._server.bind(_SOCKET_PATH)
            self._server.listen(5)
            self._server.settimeout(_SOCKET_TIMEOUT)
            return True
        except OSError as exc:
            logger.error(
                "Failed to bind single-instance socket %s: [errno %s] %s",
                _SOCKET_PATH,
                exc.errno,
                exc.strerror or exc,
            )
            if self._server is not None:
                self._server.close()
                self._server = None
            raise SingleInstanceError(f"Cannot bind {_SOCKET_PATH}: {exc}") from exc

    def start_listening(self) -> None:
        """Serve connections on a daemon thread so the UI thread never blocks."""
        if self._server is None or self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._serve, name="linxpad-single-instance", daemon=True
        )
        self._thread.start()

    def _serve(self) -> None:
        while not self._stop.is_set():
            server = self._server
            if server is None:
                break
            try:
                self._on_connection()
            except Exception:  # keep the server alive
                logger.exception("Unexpected error in single-instance server")
            if server.fileno() == -1:
                break

    @pyqtSlot()
    def _emit_show(self) -> None:
        self.show_requested.emit()

    @pyqtSlot()
    def _emit_rescan(self) -> None:
        self.rescan_requested.emit()

    def send_message(self, message: bytes) -> bool:
        """Send a message to the primary instance. Returns True if delivered."""
        if not os.path.exists(_SOCKET_PATH):
            return False
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(_SOCKET_TIMEOUT)
            try:
                sock.connect(_SOCKET_PATH)
                sock.sendall(message)
            finally:
                sock.close()
            return True
        except TimeoutError:
            logger.warning("Timed out sending message to primary instance")
            return False
        except OSError:
            return False

    def _on_connection(self) -> None:
        try:
            conn, _ = self._server.accept()
            try:
                conn.settimeout(_SOCKET_TIMEOUT)
                data = conn.recv(64)
            finally:
                conn.close()
            if data == b"show":
                self._invoke("_emit_show")
            elif data == b"rescan":
                self._invoke("_emit_rescan")
        except TimeoutError:
            logger.warning("Timed out handling single-instance connection")
        except OSError:
            pass

    def _invoke(self, slot: str) -> None:
        """Run a slot on the object's (GUI) thread."""
        QMetaObject.invokeMethod(self, slot, Qt.ConnectionType.QueuedConnection)

    def cleanup(self) -> None:
        self._stop.set()
        if self._server:
            self._server.close()
        self._thread = None
        if os.path.exists(_SOCKET_PATH):
            os.unlink(_SOCKET_PATH)
