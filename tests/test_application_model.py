"""Property tests for the Application model."""

from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.models.application import _KNOWN_KEYS, Application

_text = st.text(max_size=20)
_opt_text = st.none() | _text
_extra = st.dictionaries(
    st.text(min_size=1, max_size=10).filter(lambda k: k not in _KNOWN_KEYS),
    st.none() | st.integers() | _text | st.booleans(),
    max_size=5,
)

_apps = st.builds(
    Application,
    id=_text,
    name=_text,
    exec=_text,
    icon=_opt_text,
    icon_name=_opt_text,
    folder_id=_opt_text,
    sort_id=st.integers(),
    scan_counter=st.integers(),
    comment=_opt_text,
    desktop_id=_opt_text,
    extra=_extra,
)


# Feature: linxpad-review-fixes-round-2, Property 2: Application serialization round trip
# **Validates: Requirements 6.1**
@settings(max_examples=100)
@given(app=_apps)
def test_application_serialization_round_trip(app):
    restored = Application.from_dict(app.to_dict())
    assert restored == app
    assert restored.desktop_id == app.desktop_id
    assert restored.extra == app.extra
