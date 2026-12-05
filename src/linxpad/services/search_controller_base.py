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
from abc import ABC, abstractmethod

from PyQt6.QtCore import QThread

logger = logging.getLogger(__name__)


class SearchController(ABC):
    """Thread-safe base for search controllers.

    Subclasses implement ``_start_search`` to create and start a worker
    QThread. ``search`` cancels any running worker first, and ``cancel``
    interrupts and waits for it, so no thread is dropped while running.
    """

    CLEANUP_TIMEOUT_S = 5
    CLEANUP_TIMEOUT = CLEANUP_TIMEOUT_S * 1000  # ms

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._current_query: str | None = None
        self._worker_thread: QThread | None = None
        self._worker: QThread | None = None
        self._cleanup_in_progress = False

    def search(self, query: str) -> None:
        """Cancel any running search and start a new one for ``query``."""
        with self._lock:
            self._cleanup_worker()
            self._current_query = query
            self._worker = self._start_search(query)
            self._worker_thread = self._worker

    def cancel(self) -> None:
        """Cancel the running search and release the worker."""
        with self._lock:
            self._cleanup_worker()
            self._current_query = None

    def is_current(self, query: str) -> bool:
        """Return True if ``query`` is still the active query."""
        with self._lock:
            return self._current_query == query

    @abstractmethod
    def _start_search(self, query: str) -> QThread | None:
        """Create and start a worker for ``query``; return it."""

    def _cleanup_worker(self) -> None:
        if self._cleanup_in_progress:
            return
        self._cleanup_in_progress = True
        try:
            thread = self._worker_thread
            if thread is not None:
                thread.requestInterruption()
                thread.quit()
                if not thread.wait(self.CLEANUP_TIMEOUT):
                    logger.warning("Search thread failed to stop after %ds", self.CLEANUP_TIMEOUT_S)
                    # Keep the reference so the running thread is not destroyed.
                    return
            self._worker = None
            self._worker_thread = None
        finally:
            self._cleanup_in_progress = False
