"""Unit tests for settings validation ranges.

**Validates: Requirements 4.3, 4.5, 4.6**
"""

import os

import pytest

from linxpad.services.settings import UISettings
from linxpad.ui.settings_view import SettingsView


def _ui(tmp_path, **values) -> UISettings:
    path = os.path.join(str(tmp_path), "settings.conf")
    with open(path, "w") as f:
        for k, v in values.items():
            f.write(f"{k.replace('_', '-')}={v}\n")
    return UISettings(path)


@pytest.mark.parametrize("t", [50, 75, 100])
def test_transparency_valid_range_unchanged(tmp_path, t):
    ui = _ui(tmp_path, transparency=t)
    assert round(ui.opacity * 100) == t
    view = SettingsView(ui)
    assert view._transp_slider.value() == t
    view.deleteLater()


@pytest.mark.parametrize(
    "t,expected", [(49, 50), (10, 50), (0, 50), (-5, 50), (101, 100), (500, 100)]
)
def test_transparency_out_of_range_clamped_in_view(tmp_path, t, expected):
    ui = _ui(tmp_path, transparency=t)
    view = SettingsView(ui)
    assert view._transp_slider.minimum() == 50
    assert view._transp_slider.maximum() == 100
    assert view._transp_slider.value() == expected
    view.deleteLater()


@pytest.mark.parametrize("t,expected", [(150, 1.0), (-10, 0.0)])
def test_opacity_clamped_to_unit_interval(tmp_path, t, expected):
    assert _ui(tmp_path, transparency=t).opacity == expected


@pytest.mark.parametrize("c", [1, 8, 16])
def test_columns_valid_range(tmp_path, c):
    assert _ui(tmp_path, cols=c).cols == c


@pytest.mark.parametrize("c,expected", [(0, 1), (-3, 1), (17, 16), (100, 16)])
def test_columns_out_of_range_clamped(tmp_path, c, expected):
    assert _ui(tmp_path, cols=c).cols == expected


@pytest.mark.parametrize("r", [1, 5, 10])
def test_rows_valid_range(tmp_path, r):
    assert _ui(tmp_path, rows=r).rows == r


@pytest.mark.parametrize("r,expected", [(0, 1), (-3, 1), (11, 10), (100, 10)])
def test_rows_out_of_range_clamped(tmp_path, r, expected):
    assert _ui(tmp_path, rows=r).rows == expected
