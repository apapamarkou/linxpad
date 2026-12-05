"""Property tests for SettingsView."""

import os
import tempfile

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QKeyEvent, QMouseEvent

from linxpad.services.settings import UISettings
from linxpad.ui.settings_view import _SPACING_STEPS, SettingsView


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    cols=st.integers(5, 12),
    rows=st.integers(2, 6),
    spacing=st.sampled_from([10, 20, 30, 40, 50, 60]),
    transparency=st.integers(50, 100),
    keep=st.sampled_from(["yes", "no"]),
    web=st.sampled_from(["yes", "no"]),
)
def test_settings_file_preserved_when_unchanged(cols, rows, spacing, transparency, keep, web):
    """Property 9: Settings File Preservation on No-Change.

    **Validates: Requirements 4.1**
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "settings.conf")
        with open(path, "w") as f:
            f.write(
                f"cols={cols}\nrows={rows}\nspacing={spacing}\n"
                f"transparency={transparency}\nkeep-previous-state={keep}\n"
                f"web-search-enabled={web}\n"
            )
        os.utime(path, (1_000_000_000, 1_000_000_000))
        before = os.path.getmtime(path)

        ui = UISettings(path)
        view = SettingsView(ui)
        saved = []
        view.closed.connect(lambda *_: ui.save() if view._dirty else saved.append(False))
        view._apply_and_close()

        assert view._dirty is False
        assert view._original_values["cols"] == cols
        assert os.path.getmtime(path) == before
        view.deleteLater()


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(transparency=st.integers(90, 100))
def test_transparency_range_preserved(transparency):
    """Property 10: Transparency Range Preservation.

    **Validates: Requirements 4.4**
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "settings.conf")
        with open(path, "w") as f:
            f.write(f"transparency={transparency}\nkeep-previous-state=yes\n")

        ui = UISettings(path)
        view = SettingsView(ui)
        emitted = []
        view.closed.connect(lambda *a: emitted.append(a))
        # Change an unrelated control so the view applies and emits.
        view._keep_cb.setChecked(False)
        view._apply_and_close()
        assert len(emitted) == 1
        cols, rows, spacing, transp, keep, web = emitted[0]

        # Same persistence steps as LauncherWindow._on_settings_closed.
        ui._values["transparency"] = str(transp)
        ui.save()
        reloaded = UISettings(path)

        assert transp == transparency
        assert reloaded._values["transparency"] == str(transparency)
        assert round(reloaded.opacity * 100) == transparency
        view.deleteLater()


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    control=st.sampled_from(["cols", "rows", "spacing", "transp", "keep", "web"]),
    data=st.data(),
)
def test_settings_change_detection(control, data):
    """Property 11: Settings Change Detection.

    **Validates: Requirements 4.7**
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "settings.conf")
        ui = UISettings(path)
        view = SettingsView(ui)
        assert view._dirty is False

        widgets = {
            "cols": view._cols_slider,
            "rows": view._rows_slider,
            "spacing": view._spacing_slider,
            "transp": view._transp_slider,
        }
        if control in widgets:
            slider = widgets[control]
            new = data.draw(
                st.integers(slider.minimum(), slider.maximum()).filter(
                    lambda v: v != slider.value()
                )
            )
            slider.setValue(new)
        else:
            cb = view._keep_cb if control == "keep" else view._web_search_cb
            cb.setChecked(not cb.isChecked())

        assert view._dirty is True
        view.deleteLater()


# ── unit tests: load, change detection, save-only-when-changed, signal ───────


@pytest.fixture
def ui_settings(tmp_path):
    path = tmp_path / "settings.conf"
    path.write_text(
        "cols=8\nrows=4\nspacing=30\ntransparency=80\n"
        "keep-previous-state=no\nweb-search-enabled=yes\n"
    )
    return UISettings(str(path))


@pytest.fixture
def view(qtbot, ui_settings):
    v = SettingsView(ui_settings)
    qtbot.addWidget(v)
    v.resize(900, 700)
    v.show()
    return v


def test_load_populates_ui(view):
    assert view._cols_slider.value() == 8
    assert view._rows_slider.value() == 4
    assert view._transp_slider.value() == 80
    assert view._keep_cb.isChecked() is False
    assert view._web_search_cb.isChecked() is True
    assert view._spacing_val_label.text() == "30"
    assert view._dirty is False
    assert view.has_changes() is False


def test_modification_detected_and_revert_clears(view):
    view._cols_slider.setValue(9)
    assert view._dirty is True
    assert view.has_changes() is True
    view._cols_slider.setValue(8)
    assert view.has_changes() is False


def test_spacing_label_updates(view):
    view._spacing_slider.setValue(0)
    assert view._spacing_val_label.text() == str(_SPACING_STEPS[0])
    assert view.has_changes() is True


def test_no_signal_when_unchanged(view):
    emitted = []
    view.closed.connect(lambda *a: emitted.append(a))
    view._apply_and_close()
    assert emitted == []
    assert not view.isVisible()


def test_signal_emitted_with_values_when_changed(view):
    emitted = []
    view.closed.connect(lambda *a: emitted.append(a))
    view._cols_slider.setValue(10)
    view._keep_cb.setChecked(True)
    view._apply_and_close()
    assert len(emitted) == 1
    cols, rows, spacing, transp, keep, web = emitted[0]
    assert (cols, rows, transp, keep, web) == (10, 4, 80, True, True)
    assert spacing == 30


def test_restart_relevant_change_reports_grid_values(view):
    emitted = []
    view.closed.connect(lambda *a: emitted.append(a))
    view._rows_slider.setValue(5)
    view._apply_and_close()
    assert emitted[0][1] == 5


@pytest.mark.parametrize("key", [Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_close_keys_apply(view, key):
    emitted = []
    view.closed.connect(lambda *a: emitted.append(a))
    view._web_search_cb.setChecked(False)
    view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
    assert len(emitted) == 1


def test_other_key_does_not_close(view):
    emitted = []
    view.closed.connect(lambda *a: emitted.append(a))
    view._web_search_cb.setChecked(False)
    view.keyPressEvent(
        QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier)
    )
    assert emitted == []


def _click(view, pos):
    return QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(pos),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


def test_click_outside_panel_applies(view):
    emitted = []
    view.closed.connect(lambda *a: emitted.append(a))
    view._keep_cb.setChecked(True)
    view.mousePressEvent(_click(view, QPoint(1, 1)))
    assert len(emitted) == 1


def test_click_inside_panel_does_not_apply(view):
    emitted = []
    view.closed.connect(lambda *a: emitted.append(a))
    view._keep_cb.setChecked(True)
    view.mousePressEvent(_click(view, view._panel.geometry().center()))
    assert emitted == []


# ── slider range consistency (UISettings bounds) ─────────────────────────────


def _write_conf(tmp, cols, rows, spacing, transparency, keep, web):
    path = os.path.join(tmp, "settings.conf")
    with open(path, "w") as f:
        f.write(
            f"cols={cols}\nrows={rows}\nspacing={spacing}\n"
            f"transparency={transparency}\nkeep-previous-state={keep}\n"
            f"web-search-enabled={web}\n"
        )
    return path


@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    cols=st.integers(1, 16),
    rows=st.integers(1, 10),
    transparency=st.integers(0, 100),
)
def test_slider_range_covers_persisted_values(cols, rows, transparency):
    """Property 3: A persisted setting value is never outside its slider's range.

    **Validates: Requirements 3.4, 3.6**
    """
    with tempfile.TemporaryDirectory() as tmp:
        ui = UISettings(_write_conf(tmp, cols, rows, 10, transparency, "yes", "no"))
        view = SettingsView(ui)
        assert view._cols_slider.value() == cols
        assert view._rows_slider.value() == rows
        assert view._transp_slider.value() == transparency
        view.deleteLater()


@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    cols=st.integers(1, 16),
    rows=st.integers(1, 10),
    spacing=st.sampled_from([10, 20, 30, 40, 50, 60]),
    transparency=st.integers(0, 100),
    keep=st.sampled_from(["yes", "no"]),
    web=st.sampled_from(["yes", "no"]),
)
def test_noop_open_close_changes_nothing(cols, rows, spacing, transparency, keep, web):
    """Property 4: Opening and closing Settings without edits never changes a value.

    **Validates: Requirements 3.5**
    """
    with tempfile.TemporaryDirectory() as tmp:
        ui = UISettings(_write_conf(tmp, cols, rows, spacing, transparency, keep, web))
        view = SettingsView(ui)
        emitted = []
        view.closed.connect(lambda *a: emitted.append(a))
        assert view.has_changes() is False
        view._apply_and_close()
        assert emitted == []
        view.deleteLater()


def test_boundary_max_values_open_close_unchanged(tmp_path):
    """Regression: cols=16, rows=10, transparency=100 survive open/close."""
    path = _write_conf(str(tmp_path), 16, 10, 10, 100, "yes", "no")
    with open(path, "rb") as f:
        before = f.read()
    ui = UISettings(path)
    view = SettingsView(ui)
    emitted = []
    view.closed.connect(lambda *a: emitted.append(a))
    assert view._cols_slider.value() == 16
    assert view._rows_slider.value() == 10
    assert view._transp_slider.value() == 100
    view._apply_and_close()
    assert emitted == []
    with open(path, "rb") as f:
        assert f.read() == before
    view.deleteLater()
