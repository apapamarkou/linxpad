"""Property test for search result validation.

Feature: linxpad-review-fixes, Property 8: Search Result Validation
**Validates: Requirements 3.9**
"""

import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from PyQt6.QtCore import QCoreApplication

from linxpad.services.filesearch import FilesearchController

_app = QCoreApplication.instance()


class _CapturingController(FilesearchController):
    def __init__(self, root):
        super().__init__(root=root)
        self.workers = []

    def _start_search(self, query):
        worker = super()._start_search(query)
        self.workers.append(worker)
        return worker


@settings(
    max_examples=30,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    query_a=st.text(min_size=1, max_size=20),
    query_b=st.text(min_size=1, max_size=20),
    late_names=st.lists(st.text(min_size=1, max_size=10), min_size=1, max_size=5),
)
def test_late_results_from_cancelled_query_are_discarded(query_a, query_b, late_names):
    """Property 8: only results for the current active query reach the UI."""
    delivered = []
    with tempfile.TemporaryDirectory() as root:
        controller = _CapturingController(root)
        controller.on_result = lambda qid, r: delivered.append((qid, r))

        controller.search(query_a)
        id_a = controller.current_id
        worker_a = controller.workers[-1]
        controller.search(query_b)
        id_b = controller.current_id
        worker_b = controller.workers[-1]
        assert id_a != id_b

        # Results for A arrive late, after B became the active query.
        for name in late_names:
            worker_a.result_found.emit(id_a, {"name": name, "path": name, "is_dir": False})
        # A result for B is still delivered.
        worker_b.result_found.emit(id_b, {"name": "b", "path": "b", "is_dir": False})

        controller.cancel()

    assert all(qid == id_b for qid, _ in delivered), delivered
    assert [qid for qid, _ in delivered] == [id_b]
