"""Property test for the web URL gate in SearchView."""

import urllib.parse
from types import SimpleNamespace
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.ui.views.search_view import SearchView

_schemes = st.sampled_from(
    ["http", "https", "HTTP", "file", "javascript", "ftp", "data", "xdg-open", "", "mailto"]
)
_hosts = st.sampled_from(["", "example.com", "localhost:8080", "a.b"])
_structured = st.builds(
    lambda s, h, p: f"{s}://{h}{p}" if s else f"{h}{p}",
    _schemes,
    _hosts,
    st.text(max_size=10),
)
_urls = st.one_of(_structured, st.text(max_size=40))


def _expected(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(url)
    except ValueError:
        return False
    return p.scheme in ("http", "https") and bool(p.netloc)


# Feature: linxpad-review-fixes-round-2, Property 8: Web URL gate
# **Validates: Requirements 11.3, 11.4**
@settings(max_examples=200)
@given(url=_urls)
def test_web_url_gate(url):
    fake = SimpleNamespace(_hide=lambda: None)
    with patch("linxpad.ui.views.search_view.spawn_detached") as spawn:
        SearchView._make_url_opener(fake, url)()
    assert spawn.called == _expected(url)
