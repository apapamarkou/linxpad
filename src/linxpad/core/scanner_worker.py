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

import logging
import threading

from PyQt6.QtCore import QThread, QTimer, pyqtSignal

from ..services import DesktopScanner

logger = logging.getLogger(__name__)


class ScannerWorker(QThread):
    """Scans .desktop files in a background thread and emits results."""

    results_ready = pyqtSignal(list)  # List[dict]
    _rescan_pending = pyqtSignal()

    def __init__(self, scanner: DesktopScanner, parent=None):
        super().__init__(parent)
        self._scanner = scanner
        self._scan_requested = False
        self._scan_in_progress = False
        self._scan_lock = threading.Lock()
        self._rescan_pending.connect(self._schedule_rescan)

    def request_scan(self) -> bool:
        """Start a scan, or record the request if one is in progress.

        Returns True if a scan was started, False if the request was recorded.
        """
        with self._scan_lock:
            if self._scan_in_progress:
                self._scan_requested = True
                return False
            self._scan_in_progress = True
        self.start()
        return True

    def run(self) -> None:
        with self._scan_lock:
            self._scan_in_progress = True
        try:
            results = self._scanner.scan()
            self.results_ready.emit(results)
        except Exception:
            logger.exception("Background scan failed")
            self.results_ready.emit([])
        finally:
            with self._scan_lock:
                self._scan_in_progress = False
                pending = self._scan_requested
                self._scan_requested = False
            if pending:
                self._rescan_pending.emit()

    def _schedule_rescan(self) -> None:
        QTimer.singleShot(0, self._start_pending_scan)

    def _start_pending_scan(self) -> None:
        self.wait()  # let the finished thread fully exit before restarting
        self.request_scan()
