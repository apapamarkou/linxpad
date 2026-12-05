"""Unit tests for search thread lifecycle.

Feature: linxpad-review-fixes, Task 5.12
**Validates: Requirements 3.7, 3.8, 3.10**
"""

import gc
import logging
import os
import threading
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QCoreApplication, QThread

from linxpad.services.filesearch import FilesearchController
from linxpad.services.search_controller_base import SearchController

_app = QCoreApplication.instance()


class _BlockingThread(QThread):
    """Ignores interruption until ``release`` is set (simulates a stuck thread)."""

    def __init__(self):
        super().__init__()
        self.release = threading.Event()

    def run(self):
        self.release.wait(10)


class _StuckController(SearchController):
    CLEANUP_TIMEOUT = 100  # ms, keep tests fast

    def _start_search(self, query):
        t = _BlockingThread()
        t.start()
        return t


class _LoopThread(QThread):
    def run(self):
        while not self.isInterruptionRequested():
            self.msleep(5)


class _LoopController(SearchController):
    def _start_search(self, query):
        t = _LoopThread()
        t.start()
        return t


def _make_tree(tmp_path, n=200):
    for i in range(n):
        d = tmp_path / f"dir{i}"
        d.mkdir()
        (d / f"file{i}.txt").write_text("x")
    return str(tmp_path)


def test_thread_created_and_cleaned_up(tmp_path):
    c = FilesearchController(root=_make_tree(tmp_path, 3))
    c.search("file")
    worker = c._worker_thread
    assert isinstance(worker, QThread)
    c.cancel()
    assert worker.isFinished()
    assert c._worker_thread is None and c._worker is None


def test_new_thread_per_search(tmp_path):
    c = FilesearchController(root=_make_tree(tmp_path, 3))
    c.search("a")
    first = c._worker_thread
    c.search("b")
    second = c._worker_thread
    assert first is not second
    assert first.isFinished()
    c.cancel()


def test_cancellation_during_long_operation():
    c = _LoopController()
    c.search("q")
    worker = c._worker_thread
    assert worker.isRunning()
    c.cancel()
    assert not worker.isRunning()
    assert c._worker_thread is None


def test_reference_held_while_running_survives_gc():
    c = _LoopController()
    c.search("q")
    ref = weakref.ref(c._worker_thread)
    gc.collect()
    assert ref() is not None and ref().isRunning()
    c.cancel()


def test_stuck_thread_times_out_and_keeps_reference(caplog):
    c = _StuckController()
    c.search("q")
    worker = c._worker_thread
    try:
        with caplog.at_level(logging.WARNING):
            c.cancel()
        assert worker.isRunning()
        assert c._worker_thread is worker  # not dropped while running
        assert not c._cleanup_in_progress
    finally:
        worker.release.set()
        worker.wait(2000)


def test_timeout_warning_message(caplog):
    c = _StuckController()
    c.search("q")
    worker = c._worker_thread
    try:
        with caplog.at_level(logging.WARNING):
            c.cancel()
        assert "Search thread failed to stop after 5s" in caplog.text
    finally:
        worker.release.set()
        worker.wait(2000)


def test_no_warning_on_clean_stop(caplog):
    c = _LoopController()
    c.search("q")
    with caplog.at_level(logging.WARNING):
        c.cancel()
    assert "failed to stop" not in caplog.text


def test_cleanup_timeout_constant_is_five_seconds():
    assert SearchController.CLEANUP_TIMEOUT_S == 5
    assert SearchController.CLEANUP_TIMEOUT == 5000


def test_concurrent_cleanup_is_skipped():
    c = _LoopController()
    c.search("q")
    worker = c._worker_thread
    c._cleanup_in_progress = True
    c._cleanup_worker()
    assert c._worker_thread is worker and worker.isRunning()
    c._cleanup_in_progress = False
    c.cancel()
