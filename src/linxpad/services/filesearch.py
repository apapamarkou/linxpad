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

import os
import threading
from collections.abc import Iterator

from PyQt6.QtCore import QThread, pyqtSignal

from .search_controller_base import SearchController


def search_home(query: str, max_results: int = 50) -> Iterator[dict]:
    """Yield file/folder matches under ~ (non-hidden only)."""
    home = os.path.expanduser("~")
    query_lower = query.lower()
    count = 0

    for root, dirs, files in os.walk(home):
        # Skip hidden directories in-place so os.walk doesn't descend into them
        dirs[:] = [d for d in dirs if not d.startswith(".")]

        for name in dirs + files:
            if name.startswith("."):
                continue
            if query_lower in name.lower():
                full = os.path.join(root, name)
                yield {
                    "name": name,
                    "path": full,
                    "is_dir": os.path.isdir(full),
                }
                count += 1
                if count >= max_results:
                    return


class FilesearchWorker(QThread):
    """Walk ~ on a worker thread and emit matches incrementally."""

    result_found = pyqtSignal(int, dict)  # query_id, result
    search_finished = pyqtSignal(int)  # query_id

    def __init__(
        self,
        query: str,
        query_id: int,
        max_results: int = 50,
        root: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._query = query
        self._query_id = query_id
        self._max_results = max_results
        self._root = root if root is not None else os.path.expanduser("~")
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    def _is_cancelled(self) -> bool:
        return self._cancelled.is_set() or self.isInterruptionRequested()

    def run(self) -> None:
        query_lower = self._query.lower()
        count = 0
        try:
            for root, dirs, files in os.walk(self._root):
                if self._is_cancelled():
                    return
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for name in dirs + files:
                    if self._is_cancelled():
                        return
                    if name.startswith(".") or query_lower not in name.lower():
                        continue
                    full = os.path.join(root, name)
                    self.result_found.emit(
                        self._query_id,
                        {"name": name, "path": full, "is_dir": os.path.isdir(full)},
                    )
                    count += 1
                    if count >= self._max_results:
                        return
        finally:
            if not self._is_cancelled():
                self.search_finished.emit(self._query_id)


class FilesearchController(SearchController):
    """Starts a new FilesearchWorker thread per query."""

    def __init__(self, max_results: int = 50, root: str | None = None) -> None:
        super().__init__()
        self._max_results = max_results
        self._root = root
        self._next_id = 0
        self._active_id: int | None = None
        self.on_result = None  # callable(query_id, dict)
        self.on_finished = None  # callable(query_id)

    @property
    def current_id(self) -> int:
        return self._next_id

    def is_current_id(self, query_id: int) -> bool:
        """Return True if ``query_id`` belongs to the active query."""
        with self._lock:
            return self._active_id == query_id

    def cancel(self) -> None:
        with self._lock:
            self._active_id = None
        super().cancel()

    def _handle_result(self, query_id: int, result: dict) -> None:
        if self.on_result and self.is_current_id(query_id):
            self.on_result(query_id, result)

    def _handle_finished(self, query_id: int) -> None:
        if self.on_finished and self.is_current_id(query_id):
            self.on_finished(query_id)

    def _start_search(self, query: str) -> QThread:
        self._next_id += 1
        self._active_id = self._next_id
        worker = FilesearchWorker(query, self._next_id, self._max_results, self._root)
        worker.result_found.connect(self._handle_result)
        worker.search_finished.connect(self._handle_finished)
        worker.start()
        return worker

    def _cleanup_worker(self) -> None:
        if self._worker_thread is not None:
            self._worker_thread.cancel()
        super()._cleanup_worker()
