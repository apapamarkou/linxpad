"""Property test for file search bounds.

Feature: linxpad-review-fixes-round-2, Property 9: File search bounds and correctness
**Validates: Requirements 12.2**
"""

import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from hypothesis import given
from hypothesis import strategies as st

from linxpad.services.filesearch import iter_matches

_name = st.text(alphabet="abAB.", min_size=1, max_size=3).filter(lambda n: n not in (".", ".."))
_tree = st.recursive(
    st.just({}),
    lambda children: st.dictionaries(_name, st.one_of(st.none(), children), max_size=4),
    max_leaves=25,
)


def _build(base: str, tree: dict) -> None:
    for name, sub in tree.items():
        path = os.path.join(base, name)
        if sub is None:
            open(path, "w").close()
        else:
            os.makedirs(path, exist_ok=True)
            _build(path, sub)


def _reference(root: str, query: str, max_depth: int) -> set[str]:
    out: set[str] = set()

    def walk(cur: str, depth: int) -> None:
        for name in os.listdir(cur):
            if name.startswith("."):
                continue
            full = os.path.join(cur, name)
            if query.lower() in name.lower():
                out.add(full)
            if os.path.isdir(full) and depth + 1 < max_depth:
                walk(full, depth + 1)

    walk(root, 0)
    return out


@given(
    tree=_tree,
    query=st.text(alphabet="abAB", min_size=0, max_size=2),
    max_results=st.integers(min_value=0, max_value=10),
    max_depth=st.integers(min_value=1, max_value=4),
)
def test_file_search_bounds_and_correctness(tree, query, max_results, max_depth):
    with tempfile.TemporaryDirectory() as root:
        _build(root, tree)
        results = list(iter_matches(root, query, max_results, max_depth=max_depth))
        assert len(results) <= max_results
        for r in results:
            rel = os.path.relpath(r["path"], root)
            parts = rel.split(os.sep)
            assert query.lower() in r["name"].lower()
            assert not r["name"].startswith(".")
            assert len(parts) <= max_depth
        full = {
            r["path"] for r in iter_matches(root, query, 10**6, max_depth=max_depth)
        }
        assert full == _reference(root, query, max_depth)
