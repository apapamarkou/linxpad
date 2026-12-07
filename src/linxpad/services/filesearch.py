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
import time
from collections.abc import Callable, Iterator

from PyQt6.QtCore import QThread, pyqtSignal

from .search_controller_base import SearchController

MAX_DEPTH = 8
TIME_BUDGET_SECONDS = 5.0


def iter_matches(
    root: str,
    query: str,
    max_results: int,
    is_cancelled=lambda: False,
    max_depth: int = MAX_DEPTH,
    deadline: float | None = None,
) -> Iterator[dict]:
    """Yield non-hidden name matches under ``root`` (shared matcher)."""
    query_lower = query.lower()
    count = 0
    if max_results <= 0:
        return
    for cur, dirs, files in os.walk(root):
        if is_cancelled():
            return
        if deadline is not None and time.monotonic() > deadline:
            return
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        rel = os.path.relpath(cur, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        entries = dirs + files
        if depth + 1 >= max_depth:
            dirs.clear()
        for name in entries:
            if is_cancelled():
                return
            if deadline is not None and time.monotonic() > deadline:
                return
            if name.startswith(".") or query_lower not in name.lower():
                continue
            full = os.path.join(cur, name)
            yield {"name": name, "path": full, "is_dir": os.path.isdir(full)}
            count += 1
            if count >= max_results:
                return


def search_home(query: str, max_results: int = 50) -> Iterator[dict]:
    """Yield file/folder matches under ~ (non-hidden only)."""
    yield from iter_matches(os.path.expanduser("~"), query, max_results)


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
        deadline = time.monotonic() + TIME_BUDGET_SECONDS
        try:
            for result in iter_matches(
                self._root,
                self._query,
                self._max_results,
                self._is_cancelled,
                deadline=deadline,
            ):
                self.result_found.emit(self._query_id, result)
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
        self.on_result: Callable[[int, dict], None] | None = None
        self.on_finished: Callable[[int], None] | None = None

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
        with self._lock:
            self._next_id += 1
            self._active_id = self._next_id
            query_id = self._next_id
        worker = FilesearchWorker(query, query_id, self._max_results, self._root)
        worker.result_found.connect(self._handle_result)
        worker.search_finished.connect(self._handle_finished)
        worker.start()
        return worker

    def _cleanup_worker(self) -> None:
        if self._worker_thread is not None:
            self._worker_thread.cancel()  # type: ignore[attr-defined]  # worker is a FileSearchWorker
        super()._cleanup_worker()
