# Feature: linxpad-review-fixes, Property 18: Scan Request Queueing
import os
import threading

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from linxpad.core.scanner_worker import ScannerWorker


class _BlockingScanner:
    def __init__(self):
        self.count = 0
        self.started = threading.Event()
        self.release = threading.Event()
        self.second_started = threading.Event()

    def scan(self):
        self.count += 1
        if self.count == 1:
            self.started.set()
            self.release.wait(5)
        else:
            self.second_started.set()
        return []


@settings(
    max_examples=20, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(extra_requests=st.integers(min_value=1, max_value=10))
def test_scan_request_during_scan_is_queued_and_runs_after(extra_requests):
    """**Validates: Requirements 10.1, 10.2**"""
    scanner = _BlockingScanner()
    worker = ScannerWorker(scanner)

    assert worker.request_scan() is True
    assert scanner.started.wait(5)

    for _ in range(extra_requests):
        assert worker.request_scan() is False
    assert worker._scan_requested is True  # queued, not dropped

    scanner.release.set()
    from PyQt6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])
    started_again = False
    for _ in range(100):
        app.processEvents()
        if scanner.second_started.wait(0.02):
            started_again = True
            break
    worker.wait(5000)

    assert started_again, "queued request was dropped; second scan never started"
    assert scanner.count == 2  # coalesced into exactly one extra scan
