import json

import pytest

from linxpad.services.config import ConfigService
from linxpad.utils import migration
from linxpad.utils.migration import MigrationError, migrate_state


def _write_v1(path):
    state = {
        "applications": {"a": {"id": "a", "name": "A", "exec": "a", "sortId": 0}},
        "folders": {},
    }
    path.write_text(json.dumps(state))
    return path.read_text()


def test_rollback_restores_original_on_failure(tmp_path, monkeypatch):
    cfg = tmp_path / "apps.json"
    original = _write_v1(cfg)

    def boom(_state):
        raise RuntimeError("boom")

    monkeypatch.setattr(migration, "_migrate_v1_to_v2", boom)
    with pytest.raises(MigrationError):
        migrate_state(str(cfg))
    assert cfg.read_text() == original


def test_config_load_degrades_to_defaults_and_records_error(tmp_path, monkeypatch):
    cfg = tmp_path / "apps.json"
    original = _write_v1(cfg)
    monkeypatch.setattr(migration, "_migrate_v1_to_v2", lambda s: 1 / 0)

    service = ConfigService(str(cfg))
    assert service.load() == ({}, {})
    assert service.last_migration_error
    assert cfg.read_text() == original


def test_no_error_recorded_on_success(tmp_path):
    cfg = tmp_path / "apps.json"
    _write_v1(cfg)
    service = ConfigService(str(cfg))
    apps, _ = service.load()
    assert "a" in apps
    assert service.last_migration_error is None


def test_migration_failure_without_backup_path_has_no_corrupt_backup(tmp_path, monkeypatch):
    cfg = tmp_path / "apps.json"
    _write_v1(cfg)
    monkeypatch.setattr(migration, "_migrate_v1_to_v2", lambda s: 1 / 0)
    service = ConfigService(str(cfg))
    service.load()
    assert service.corrupt_backup_path is None
    assert service.save({}, {}) is True
