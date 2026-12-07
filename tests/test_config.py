import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from linxpad.models import Application, Folder
from linxpad.services.config import ConfigService


@pytest.fixture
def tmp_config(tmp_path):
    return ConfigService(str(tmp_path / "apps.json"))


def test_save_and_load_roundtrip(tmp_path):
    config = ConfigService(str(tmp_path / "apps.json"))
    app = Application(
        id="a1", name="Firefox", exec="firefox.desktop", icon_name="firefox", sort_id=0
    )
    folder = Folder(id="f1", name="Dev", app_ids=["a1"], sort_id=1)
    config.save({"a1": app}, {"f1": folder})

    apps, folders = config.load()
    assert "a1" in apps
    assert apps["a1"].name == "Firefox"
    assert apps["a1"].exec == "firefox.desktop"
    assert "f1" in folders
    assert folders["f1"].app_ids == ["a1"]


def test_load_missing_file_returns_empty(tmp_path):
    config = ConfigService(str(tmp_path / "apps.json"))
    apps, folders = config.load()
    assert apps == {}
    assert folders == {}


def test_is_empty(tmp_path):
    config = ConfigService(str(tmp_path / "apps.json"))
    assert config.is_empty()
    config.save({}, {})
    assert not config.is_empty()


def test_load_corrupt_file(tmp_path):
    cfg_file = tmp_path / "apps.json"
    cfg_file.write_text("not json")
    svc = ConfigService(str(cfg_file))
    apps, folders = svc.load()
    assert apps == {} and folders == {}


# ── Property-Based Tests for Scan Counter Persistence ───────────────────────


@given(
    scan_counters=st.lists(
        st.integers(min_value=0, max_value=100),
        min_size=0,
        max_size=20,
    )
)
@settings(max_examples=150, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_scan_counter_persistence_round_trip(tmp_path, scan_counters):
    """**Validates: Requirements 1.2, 1.3**

    Verify serialize → deserialize preserves all scan_counter values exactly.
    Generates random launcher states with various scan_counter values (0-100)
    and tests 150+ iterations for edge cases.
    """
    config = ConfigService(str(tmp_path / "apps.json"))

    apps = {}
    folders = {}

    for idx, counter in enumerate(scan_counters):
        app_id = f"app_{idx}"
        app = Application(
            id=app_id,
            name=f"TestApp{idx}",
            exec=f"testapp{idx}.desktop",
            icon_name="application-x-executable",
            sort_id=idx,
            scan_counter=counter,
        )
        apps[app_id] = app

    # Save to disk
    config.save(apps, folders)

    # Verify file contains scan_counter
    with open(tmp_path / "apps.json") as f:
        raw = json.load(f)

    for app_id, stored_app in raw.get("applications", {}).items():
        expected_counter = apps[app_id].scan_counter
        assert "scan_counter" in stored_app, f"Missing scan_counter in serialized data for {app_id}"
        assert (
            stored_app["scan_counter"] == expected_counter
        ), f"scan_counter mismatch: expected {expected_counter}, got {stored_app['scan_counter']}"

    # Load from disk and verify round-trip
    loaded_apps, loaded_folders = config.load()

    assert len(loaded_apps) == len(apps), "App count mismatch after load"

    for app_id, original_app in apps.items():
        loaded_app = loaded_apps[app_id]
        assert loaded_app.scan_counter == original_app.scan_counter, (
            f"scan_counter not preserved for {app_id}: "
            f"expected {original_app.scan_counter}, got {loaded_app.scan_counter}"
        )


# ── Property-Based Tests for Settings Migration Preservation ─────────────────


@given(
    apps=st.lists(
        st.fixed_dictionaries(
            {
                "id": st.text(
                    min_size=1,
                    max_size=30,
                    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
                ),
                "name": st.text(min_size=1, max_size=50),
                "exec": st.text(min_size=1, max_size=100),
                "sortId": st.integers(min_value=0, max_value=1000),
                "folderId": st.one_of(st.none(), st.text(min_size=1, max_size=30)),
                "icon_name": st.one_of(st.none(), st.text(min_size=1, max_size=50)),
            }
        ),
        min_size=0,
        max_size=30,
    ),
    folders=st.lists(
        st.fixed_dictionaries(
            {
                "id": st.text(
                    min_size=1,
                    max_size=30,
                    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
                ),
                "name": st.text(min_size=1, max_size=50),
                "app_ids": st.lists(st.text(min_size=1, max_size=30), max_size=20),
                "sortId": st.integers(min_value=0, max_value=100),
            }
        ),
        min_size=0,
        max_size=10,
    ),
)
@settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_settings_migration_preservation(tmp_path, apps, folders):
    """**Property 19: Settings Migration Preservation**

    **Validates: Requirements 14.2**

    Generate v1 config with tile positions and folders.
    Verify migration preserves all positions and structures:
    - App sortId (tile position) preserved
    - App folderId (folder membership) preserved
    - App name, exec fields preserved
    - scan_counter initialized to 0 for all apps
    - All folder structures (name, app_ids, sortId) preserved
    - State version bumped to STATE_VERSION
    """
    from linxpad.utils.migration import STATE_VERSION, migrate_state

    config_file = tmp_path / "v1_state.json"
    v1_state = {
        "version": 1,
        "applications": {},
        "folders": {},
    }

    # Deduplicate apps by id (last wins) to avoid ambiguity
    deduped_apps: dict = {}
    for app in apps:
        deduped_apps[app["id"]] = app

    # Deduplicate folders by id
    deduped_folders: dict = {}
    for folder in folders:
        deduped_folders[folder["id"]] = folder

    # Build v1 state: apps without scan_counter, folders as-is
    for app in deduped_apps.values():
        v1_state["applications"][app["id"]] = app

    for folder in deduped_folders.values():
        v1_state["folders"][folder["id"]] = folder

    # Write v1 state
    with open(config_file, "w", encoding="utf-8") as f:
        json.dump(v1_state, f)

    # Run migration
    migrated_state = migrate_state(str(config_file))

    # Verify version updated
    assert migrated_state is not None, "Migration returned None"
    assert migrated_state["version"] == STATE_VERSION, f"Version should be {STATE_VERSION}"

    # Verify all app positions preserved
    for app_id, app in deduped_apps.items():
        migrated_app = migrated_state["applications"].get(app_id)
        assert migrated_app is not None, f"App {app_id} lost during migration"
        assert migrated_app["sortId"] == app["sortId"], f"sortId not preserved for {app_id}"
        assert migrated_app.get("folderId") == app.get(
            "folderId"
        ), f"folderId not preserved for {app_id}"
        assert migrated_app["name"] == app["name"], f"name not preserved for {app_id}"
        assert migrated_app["exec"] == app["exec"], f"exec not preserved for {app_id}"
        # scan_counter added with default 0 for all v1 apps
        assert "scan_counter" in migrated_app, f"scan_counter not added for {app_id}"
        assert migrated_app["scan_counter"] == 0, f"scan_counter should be 0 for {app_id}"

    # Verify all folder structures preserved
    for folder_id, folder in deduped_folders.items():
        migrated_folder = migrated_state["folders"].get(folder_id)
        assert migrated_folder is not None, f"Folder {folder_id} lost during migration"
        assert (
            migrated_folder["name"] == folder["name"]
        ), f"folder name not preserved for {folder_id}"
        assert (
            migrated_folder["app_ids"] == folder["app_ids"]
        ), f"app_ids not preserved for {folder_id}"
        assert (
            migrated_folder["sortId"] == folder["sortId"]
        ), f"folder sortId not preserved for {folder_id}"


@given(
    apps=st.lists(
        st.fixed_dictionaries(
            {
                "id": st.text(min_size=1, max_size=20),
                "name": st.text(min_size=1, max_size=30),
                "exec": st.text(min_size=1, max_size=50),
            }
        ),
        min_size=1,
        max_size=10,
    )
)
@settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_unknown_key_preservation(tmp_path, apps):
    """**Property 20: Unknown Key Preservation**

    **Validates: Requirements 14.3**

    Generate config with unknown keys.
    Verify load → save preserves unknown keys.
    """
    config = ConfigService(str(tmp_path / "apps.json"))

    # Build raw JSON directly (bypassing Application model) so unknown keys are present
    raw_data = {
        "applications": {},
        "folders": {},
        "version": 2,
    }
    for app in apps:
        app_id = app["id"]
        raw_data["applications"][app_id] = {
            "id": app_id,
            "name": app["name"],
            "exec": app["exec"],
            "icon": None,
            "icon_name": None,
            "folderId": None,
            "sortId": 0,
            "scan_counter": 0,
            "comment": None,
            # Unknown fields that should survive round-trip
            "unknown_field": "should be preserved",
            "another_unknown": 12345,
            "nested_unknown": {"key": "value"},
        }

    with open(tmp_path / "apps.json", "w", encoding="utf-8") as f:
        json.dump(raw_data, f)

    # Load via ConfigService then save back
    loaded_apps, loaded_folders = config.load()
    config.save(loaded_apps, loaded_folders)

    # Read raw file to verify unknown keys survived
    with open(tmp_path / "apps.json") as f:
        saved_raw = json.load(f)

    for app in apps:
        app_id = app["id"]
        stored = saved_raw["applications"].get(app_id, {})
        assert "unknown_field" in stored, f"Unknown key lost for {app_id}"
        assert stored["unknown_field"] == "should be preserved"
        assert stored["another_unknown"] == 12345
        assert stored["nested_unknown"] == {"key": "value"}


# ── Property-Based Tests for Scan Counter Edge Cases ────────────────────────


@given(
    counters=st.lists(
        st.one_of(
            st.integers(min_value=0, max_value=0),  # Exactly 0
            st.integers(min_value=1, max_value=1),  # Exactly 1
            st.integers(min_value=2, max_value=2),  # Exactly 2
            st.integers(min_value=3, max_value=3),  # Exactly 3 (threshold)
            st.integers(min_value=99, max_value=100),  # Near max
            st.integers(min_value=999, max_value=1000),  # Large values
        ),
        min_size=1,
        max_size=50,
    )
)
@settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_scan_counter_edge_cases(tmp_path, counters):
    """**Validates: Requirements 1.2, 1.3**

    Test edge cases: 0, 1, 2, 3 (threshold), near-max, and large values.
    """
    config = ConfigService(str(tmp_path / "apps.json"))

    apps = {}
    for idx, counter in enumerate(counters):
        app_id = f"edge_app_{idx}"
        app = Application(
            id=app_id,
            name=f"EdgeApp{idx}",
            exec=f"edge{idx}.desktop",
            sort_id=idx,
            scan_counter=counter,
        )
        apps[app_id] = app

    config.save(apps, {})
    loaded_apps, _ = config.load()

    for app_id, original in apps.items():
        loaded = loaded_apps[app_id]
        assert (
            loaded.scan_counter == original.scan_counter
        ), f"Edge case failed for counter={original.scan_counter}"


# ── Property-Based Tests for Unknown Key Preservation ────────────────────────

_KNOWN_TOP_LEVEL = {"version", "applications", "folders"}
_json_values = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(min_value=-1000, max_value=1000),
        st.text(max_size=20),
    ),
    lambda children: st.one_of(
        st.lists(children, max_size=3),
        st.dictionaries(st.text(max_size=10), children, max_size=3),
    ),
    max_leaves=6,
)


@given(
    unknown=st.dictionaries(
        st.text(min_size=1, max_size=20).filter(lambda k: k not in _KNOWN_TOP_LEVEL),
        _json_values,
        min_size=1,
        max_size=5,
    ),
    n_apps=st.integers(min_value=0, max_value=5),
)
@settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_unknown_top_level_key_preservation(tmp_path, unknown, n_apps):
    """**Property 20: Unknown Top-Level Key Preservation**

    **Validates: Requirements 14.3**

    Generate config with unknown top-level keys.
    Verify load → save preserves the unknown keys and their values.
    """
    config_file = tmp_path / "apps.json"
    state = {
        "version": 2,
        "applications": {
            f"a{i}": {
                "id": f"a{i}",
                "name": f"App{i}",
                "exec": f"app{i}.desktop",
                "icon_name": "x",
                "sortId": i,
                "scan_counter": 0,
            }
            for i in range(n_apps)
        },
        "folders": {},
        **unknown,
    }
    config_file.write_text(json.dumps(state), encoding="utf-8")

    svc = ConfigService(str(config_file))
    apps, folders = svc.load()
    svc.save(apps, folders)

    saved = json.loads(config_file.read_text(encoding="utf-8"))
    for key, value in unknown.items():
        assert key in saved, f"Unknown key {key!r} lost after load → save"
        assert saved[key] == value, f"Unknown key {key!r} value changed"


def test_backup_copy_failure_blocks_save(tmp_path, monkeypatch):
    """**Validates: Requirements 1.4**"""
    from linxpad.services import config as config_mod

    cfg = tmp_path / "apps.json"
    cfg.write_text("not json")
    monkeypatch.setattr(
        config_mod.shutil, "copy2", lambda *a, **k: (_ for _ in ()).throw(OSError("nope"))
    )
    svc = ConfigService(str(cfg))
    assert svc.load() == ({}, {})
    assert svc.corrupt_backup_path is None
    assert svc.save({}, {}) is False
    assert "nope" in svc.last_save_error
    assert cfg.read_text() == "not json"


def test_bad_entry_among_good_ones(tmp_path):
    """**Validates: Requirements 2.1**"""
    cfg = tmp_path / "apps.json"
    good = Application(id="g", name="G", exec="g", sort_id=0).to_dict()
    cfg.write_text(
        json.dumps({"version": 2, "applications": {"g": good, "bad": "oops"}, "folders": {}})
    )
    svc = ConfigService(str(cfg))
    apps, _ = svc.load()
    assert list(apps) == ["g"]
    assert svc.last_load_error.startswith("applications:bad: ")


def test_save_return_values_and_error_state(tmp_path, monkeypatch):
    """**Validates: Requirements 2.4, 2.5**"""
    svc = ConfigService(str(tmp_path / "apps.json"))
    assert svc.save({}, {}) is True
    assert svc.last_save_error is None
    monkeypatch.setattr(
        "linxpad.services.config.os.replace", lambda *a: (_ for _ in ()).throw(OSError("disk full"))
    )
    assert svc.save({}, {}) is False
    assert "disk full" in svc.last_save_error
    monkeypatch.undo()
    assert svc.save({}, {}) is True
    assert svc.last_save_error is None
