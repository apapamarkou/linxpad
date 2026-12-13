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
import time

from PyQt6.QtCore import QTimer

from ...services import WebSearchWorker, search_home

logger = logging.getLogger(__name__)


class SearchService:
    """Computes search results from a query; UI only renders what this returns."""

    def __init__(self, state):
        self._state = state

    def app_results(self, query: str) -> list[dict]:
        return sorted(
            [
                {**a.to_dict(), "type": "app"}
                for a in self._state.apps.values()
                if query in a.name.lower() or query in (a.comment or "").lower()
            ],
            key=lambda x: x["name"].lower(),
        )

    def file_results(self, query: str) -> list[dict]:
        return list(search_home(query))

    @staticmethod
    def needs_web_search(query: str) -> bool:
        return len(query) > 8

    @staticmethod
    def show_web_search(query: str, web_search_enabled: bool) -> bool:
        return web_search_enabled and SearchService.needs_web_search(query)


class WebSearchController:
    """Owns the debounce timer and WebSearchWorker; decoupled from the window."""

    DELAY_MS = 1500
    CLEANUP_TIMEOUT_MS = 5000  # 5 seconds timeout for stuck threads

    def __init__(self, on_results, web_search_enabled=False):
        """on_results(results: list) called when search completes.

        web_search_enabled: bool or zero-arg callable returning bool (default off).
        """
        self._on_results = on_results
        self._enabled = web_search_enabled
        self._worker: WebSearchWorker | None = None
        self._retired: set = set()
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._run)
        self._pending: str = ""
        self._thread_start_time: float | None = None
        self._thread_timeout_timer = QTimer()
        self._thread_timeout_timer.setSingleShot(True)
        self._thread_timeout_timer.timeout.connect(self._on_thread_timeout)

    def _is_enabled(self) -> bool:
        return bool(self._enabled() if callable(self._enabled) else self._enabled)

    def search(self, query: str) -> None:
        if not self._is_enabled() or not SearchService.needs_web_search(query):
            self._timer.stop()
            return
        self._pending = query
        self._timer.start(self.DELAY_MS)

    def cancel(self) -> None:
        self._timer.stop()
        self._stop_thread_timeout_timer()
        if self._worker and self._worker.isRunning():
            self._worker.quit()

    def _run(self) -> None:
        if not self._is_enabled():
            return
        if self._worker and self._worker.isRunning():
            self._worker.quit()
            self._cleanup_worker()
        self._worker = WebSearchWorker(self._pending)
        self._worker.results_ready.connect(self._on_results)
        self._worker.search_done.connect(self._cleanup_worker)
        self._worker.start()
        self._thread_start_time = time.time()
        self._thread_timeout_timer.start(self.CLEANUP_TIMEOUT_MS)

    def _cleanup_worker(self) -> None:
        """Release worker reference and stop timeout timer."""
        self._stop_thread_timeout_timer()
        self._thread_start_time = None
        w = self._worker
        if w:
            self._worker = None
            if w.isRunning():
                # Keep a reference until the OS thread exits, else Qt aborts
                # with "QThread: Destroyed while thread is still running".
                self._retired.add(w)
                w.finished.connect(lambda w=w: self._retire_done(w))
            else:
                w.deleteLater()

    def _retire_done(self, w) -> None:
        self._retired.discard(w)
        w.deleteLater()

    def _stop_thread_timeout_timer(self) -> None:
        """Stop the thread timeout timer if running."""
        if self._thread_timeout_timer.isActive():
            self._thread_timeout_timer.stop()

    def _on_thread_timeout(self) -> None:
        """Called when a thread doesn't complete within the timeout."""
        if not self._worker or not self._worker.isRunning():
            return
        elapsed = time.time() - self._thread_start_time if self._thread_start_time else 0
        logger.warning(
            "Web search thread exceeded timeout after %.1fs; initiating cleanup",
            elapsed,
        )
        self._worker.requestInterruption()
        self._cleanup_worker()
