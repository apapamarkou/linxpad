"""Property test for search thread safety.

Feature: linxpad-review-fixes, Property 5: Search Thread Safety
**Validates: Requirements 3.1**
"""

import os
import threading

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from PyQt6.QtCore import QCoreApplication, QThread

from linxpad.services.search_controller_base import SearchController


class _RecordingWorker(QThread):
    def __init__(self, query, sink):
        super().__init__()
        self._query = query
        self._sink = sink

    def run(self):
        self._sink.append((self._query, threading.current_thread().ident))


class _TestController(SearchController):
    def __init__(self):
        super().__init__()
        self.records = []

    def _start_search(self, query):
        worker = _RecordingWorker(query, self.records)
        worker.start()
        return worker


_app = QCoreApplication.instance()


@settings(
    max_examples=50,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(query=st.text(min_size=0, max_size=50))
def test_search_executes_off_ui_thread(query):
    """Property 5: search execution thread differs from the UI thread."""
    ui_thread_id = threading.current_thread().ident
    controller = _TestController()
    controller.search(query)
    assert controller._worker.wait(5000)
    controller.cancel()

    assert controller.records == [(query, controller.records[0][1])]
    assert controller.records[0][1] != ui_thread_id
