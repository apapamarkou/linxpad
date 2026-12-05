import json
import os
import tempfile

from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.services.config import ConfigService

non_object_json = st.one_of(
    st.lists(st.integers(), max_size=5),
    st.integers(),
    st.text(max_size=20),
    st.booleans(),
    st.none(),
).map(lambda v: json.dumps(v).encode("utf-8"))


def _invalid_json(b: bytes) -> bool:
    try:
        json.loads(b.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return True
    return False


invalid_bytes = st.binary(min_size=1, max_size=64).filter(_invalid_json)


# Feature: linxpad-review-fixes-round-2, Property 1: Corrupt configuration preservation
# **Validates: Requirements 1.1, 1.2, 1.3, 1.5**
@settings(max_examples=100, deadline=None)
@given(content=st.one_of(non_object_json, invalid_bytes))
def test_corrupt_config_preserved(content):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "apps.json")
        with open(path, "wb") as f:
            f.write(content)

        svc = ConfigService(path)
        apps, folders = svc.load()

        assert (apps, folders) == ({}, {})
        with open(path, "rb") as f:
            assert f.read() == content
        assert svc.corrupt_backup_path is not None
        with open(svc.corrupt_backup_path, "rb") as f:
            assert f.read() == content
