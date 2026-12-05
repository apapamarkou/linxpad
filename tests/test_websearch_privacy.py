"""Property test for privacy toggle enforcement.

Feature: linxpad-review-fixes, Property 7: Privacy Toggle Enforcement
**Validates: Requirements 3.5**

The project uses urllib (not ``requests``), so the HTTP entry point
``linxpad.services.websearch.urlopen`` is mocked.
"""

import os
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from PyQt6.QtCore import QCoreApplication

from linxpad.ui.services.search_service import WebSearchController

_app = QCoreApplication.instance()


def _pump(seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        _app.processEvents()
        time.sleep(0.005)


@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(query=st.text(min_size=9, max_size=60).filter(lambda s: len(s.strip()) > 8))
def test_no_http_request_when_web_search_disabled(query):
    results = []
    with patch("linxpad.services.websearch.urlopen") as mock_urlopen:
        controller = WebSearchController(results.append, web_search_enabled=False)
        controller.DELAY_MS = 0
        controller.search(query)
        _pump(0.1)
        worker = getattr(controller, "_worker", None)
        if worker is not None:
            worker.wait(2000)
        _pump(0.02)
        controller.cancel()

    assert mock_urlopen.call_count == 0
