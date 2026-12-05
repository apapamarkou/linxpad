"""Property tests for SettingsView."""

import os
import tempfile

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from linxpad.services.settings import UISettings
from linxpad.ui.settings_view import SettingsView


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
