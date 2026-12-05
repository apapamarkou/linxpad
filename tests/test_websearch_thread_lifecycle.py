"""Test web search thread lifecycle management.
Feature: linxpad-review-fixes, Property 8: Thread Lifecycle Management
**Validates: Requirements 3.7, 3.8**
"""

import os
import time
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QCoreApplication

from linxpad.ui.services.search_service import WebSearchController

_app = QCoreApplication.instance()


def _wait(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        _app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


def _fake_urlopen():
    resp = MagicMock()
    resp.read.return_value = b""
    cm = MagicMock()
    cm.__enter__.return_value = resp
    return cm


def _controller(results):
    c = WebSearchController(results.append, web_search_enabled=True)
    c.DELAY_MS = 0
    return c


def test_creates_new_thread_for_each_search():
    results = []
    with patch("linxpad.services.websearch.urlopen", return_value=_fake_urlopen()):
        c = _controller(results)
        c.search("query number one")
        assert _wait(lambda: c._worker is not None)
        first = c._worker
        assert _wait(lambda: c._worker is None)
        c.search("query number two")
        assert _wait(lambda: c._worker is not None)
        assert c._worker is not first
        assert _wait(lambda: c._worker is None)


def test_thread_cleanup_on_completion():
    results = []
    with patch("linxpad.services.websearch.urlopen", return_value=_fake_urlopen()):
        c = _controller(results)
        c.search("query number one")
        assert _wait(lambda: len(results) > 0)
        assert _wait(lambda: c._worker is None), "Worker reference not cleaned up"


def test_thread_cleanup_on_cancellation():
    results = []
    with patch("linxpad.services.websearch.urlopen", return_value=_fake_urlopen()):
        c = _controller(results)
        c.search("query number one")
        assert _wait(lambda: c._worker is not None or len(results) > 0)
        c.cancel()
        assert _wait(lambda: c._worker is None), "Worker reference not cleaned up"
