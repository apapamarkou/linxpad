"""Unit tests for ScannerWorker scan request queue. Requirements 10.1-10.4."""

import os
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QCoreApplication

from linxpad.core.scanner_worker import ScannerWorker

_app = QCoreApplication.instance() or QCoreApplication([])


class _Scanner:
    def __init__(self, block_first=False):
        self.count = 0
        self.block_first = block_first
        self.first_started = threading.Event()
        self.release = threading.Event()
        if not block_first:
            self.release.set()

    def scan(self):
        self.count += 1
        if self.count == 1:
            self.first_started.set()
            self.release.wait(5)
        return []


def _pump_until(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        _app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


def _idle(worker):
    return not worker._scan_in_progress and not worker._scan_requested and worker.isFinished()


def test_single_request_runs_immediately():
    scanner = _Scanner()
    worker = ScannerWorker(scanner)
    assert worker.request_scan() is True
    assert _pump_until(lambda: scanner.count == 1 and _idle(worker))
    worker.wait(5000)
    assert scanner.count == 1


def test_requests_during_scan_are_coalesced_into_one_followup():
    scanner = _Scanner(block_first=True)
    worker = ScannerWorker(scanner)
    assert worker.request_scan() is True
    assert scanner.first_started.wait(5)

    assert [worker.request_scan() for _ in range(5)] == [False] * 5
    assert worker._scan_requested is True

    scanner.release.set()
    assert _pump_until(lambda: scanner.count >= 2 and _idle(worker))
    _pump_until(lambda: False, 0.3)  # allow any spurious extra scan to appear
    worker.wait(5000)
    assert scanner.count == 2


def test_queued_request_runs_after_current_scan_completes():
    scanner = _Scanner(block_first=True)
    worker = ScannerWorker(scanner)
    worker.request_scan()
    assert scanner.first_started.wait(5)
    worker.request_scan()
    assert scanner.count == 1  # follow-up must not start while first is running

    scanner.release.set()
    assert _pump_until(lambda: scanner.count == 2 and _idle(worker))
    worker.wait(5000)
    assert worker._scan_requested is False
    assert worker._scan_in_progress is False


def test_no_followup_when_no_request_queued():
    scanner = _Scanner()
    worker = ScannerWorker(scanner)
    worker.request_scan()
    assert _pump_until(lambda: _idle(worker))
    _pump_until(lambda: False, 0.2)
    assert scanner.count == 1
