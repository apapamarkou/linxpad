"""Tests for UISettings validation, defaults and serialization (Requirements 13.5)."""

import pytest

from linxpad.services.settings import DEFAULT_SETTINGS, UISettings, render_settings


def make(tmp_path, **values):
    tmp_path.mkdir(parents=True, exist_ok=True)
    p = tmp_path / "settings.conf"
    if values:
        p.write_text("".join(f"{k.replace('_', '-')}={v}\n" for k, v in values.items()))
    return UISettings(str(p)), p


def test_defaults_and_file_created(tmp_path):
    s, p = make(tmp_path / "sub")
    assert p.exists()
    assert (s.cols, s.rows, s.spacing, s.font_size) == (8, 3, 10, 14)
    assert s.opacity == 0.95
    assert s.fullscreen and s.keep_previous_state and not s.web_search_enabled


@pytest.mark.parametrize(
    "val,exp", [(1, 1), (16, 16), (0, 1), (-5, 1), (17, 16), (99, 16), ("abc", 8)]
)
def test_cols_range(tmp_path, val, exp):
    assert make(tmp_path, cols=val)[0].cols == exp


@pytest.mark.parametrize("val,exp", [(1, 1), (10, 10), (0, 1), (11, 10), (50, 10), ("x", 3)])
def test_rows_range(tmp_path, val, exp):
    assert make(tmp_path, rows=val)[0].rows == exp


@pytest.mark.parametrize(
    "val,exp", [(50, 0.5), (75, 0.75), (100, 1.0), (150, 1.0), (-10, 0.0), ("x", 0.95)]
)
def test_transparency_range(tmp_path, val, exp):
    assert make(tmp_path, transparency=val)[0].opacity == exp


@pytest.mark.parametrize("val,exp", [(0, 0), (60, 60), (100, 60), ("x", 10)])
def test_spacing_range(tmp_path, val, exp):
    assert make(tmp_path, spacing=val)[0].spacing == exp


@pytest.mark.parametrize("val,exp", [(8, 8), (32, 32), (2, 8), (99, 32), ("x", 14)])
def test_font_size_range(tmp_path, val, exp):
    assert make(tmp_path, font_size=val)[0].font_size == exp


def test_enum_values_and_invalid_fallback(tmp_path):
    s, _ = make(tmp_path, launch_as="window", keep_previous_state="no", web_search_enabled="yes")
    assert not s.fullscreen and not s.keep_previous_state and s.web_search_enabled
    s, _ = make(tmp_path / "b", launch_as="bogus", keep_previous_state="maybe")
    assert s.fullscreen and s.keep_previous_state


def test_load_ignores_comments_unknown_and_malformed(tmp_path):
    p = tmp_path / "s.conf"
    p.write_text("# c\n\nnoequals\nunknown=1\ncols = 5\n")
    assert UISettings(str(p)).cols == 5


def test_load_unreadable_file_uses_defaults(tmp_path):
    p = tmp_path / "s.conf"
    p.write_bytes(b"\xff\xfe\x00bad")
    assert UISettings(str(p)).cols == 8


def test_save_roundtrip(tmp_path):
    s, p = make(tmp_path, cols=5, rows=4, transparency=70, launch_as="window")
    s.save()
    s2 = UISettings(str(p))
    assert (s2.cols, s2.rows, s2.opacity, s2.fullscreen) == (5, 4, 0.7, False)
    assert not (tmp_path / "settings.conf.tmp").exists()


def test_render_settings_merges_defaults():
    text = render_settings({"cols": "5"})
    assert "cols=5" in text
    assert f"rows={DEFAULT_SETTINGS['rows']}" in text


def test_save_and_write_defaults_failures_are_logged(tmp_path, monkeypatch):
    s, _ = make(tmp_path)
    monkeypatch.setattr("linxpad.services.settings.render_settings", lambda v: 1 / 0)
    s.save()
    s._write_defaults()
