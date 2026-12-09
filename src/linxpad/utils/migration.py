#  _     _                            _
# | |   (_)_ __ __  ___ __   __ _  __| |
# | |   | | '_ \\ \/ / '_ \ / _` |/ _` |
# | |___| | | | |>  <| |_) | (_| | (_| |
# |_____|_|_| |_/_/\_\ .__/ \__,_|\__,_|
#                    |_|
#
# Author: Andrianos Papamarkou
# Licence: GPL3
# https://github.com/apapamarkou/linxpad
# https://apapamarkou.github.io/linxpad/

"""State migration utilities for backward compatibility."""

import json
import logging
import os
import shutil

logger = logging.getLogger(__name__)

STATE_VERSION = 3


class MigrationError(Exception):
    """Raised when state migration fails."""

    pass


class CorruptStateError(MigrationError):
    """Raised when the state file cannot be read or is not a JSON object."""


def migrate_state(config_file: str) -> dict | None:
    """Migrate state file from v1 to v2 if needed.

    Returns the loaded state dict after migration, or None if migration failed.
    Creates a .bak backup before migration.

    Raises MigrationError if migration fails critically.
    """
    if not os.path.exists(config_file):
        return None

    try:
        with open(config_file, encoding="utf-8") as f:
            state = json.load(f)
    except Exception as e:
        logger.exception("Failed to read config file for migration")
        raise CorruptStateError(f"Failed to read config file: {e}") from e

    if not isinstance(state, dict):
        raise CorruptStateError(f"Config file is not a JSON object (got {type(state).__name__})")

    current_version = state.get("version", 1)

    if current_version >= STATE_VERSION:
        return state

    logger.info(f"Migrating state from v{current_version} to v{STATE_VERSION}")

    backup_file = config_file + ".bak"
    try:
        shutil.copy2(config_file, backup_file)
    except Exception as e:
        logger.error(f"Failed to create backup file: {e}")
        raise MigrationError(f"Failed to create backup: {e}") from e

    try:
        if current_version < 2:
            state = _migrate_v1_to_v2(state)
        state = _migrate_v2_to_v3(state)
        state["version"] = STATE_VERSION

        tmp_file = config_file + ".tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp_file, config_file)

        logger.info(f"Successfully migrated state to v{STATE_VERSION}")
        return state

    except Exception as e:
        logger.error(f"Migration step v{current_version}->v{STATE_VERSION} failed: {e}")
        try:
            if os.path.exists(backup_file):
                os.replace(backup_file, config_file)
                logger.info("Rolled back to backup state")
        except Exception:
            logger.exception("Failed to rollback migration")
        raise MigrationError(f"Migration failed: {e}") from e


def migrate_v1_to_v2(state: dict) -> dict:
    """Public entry point: add scan_counter to all apps in a v1 state dict."""
    return _migrate_v1_to_v2(state)


def _migrate_v1_to_v2(state: dict) -> dict:
    """Add scan_counter field to all applications.

    v1 state format:
        {"applications": {"app_id": {"id": ..., "name": ..., "exec": ..., ...}}}

    v2 state format:
        {"applications": {"app_id": {"id": ..., "name": ..., "exec": ..., "scan_counter": 0, ...}}, "version": 2}
    """
    apps = state.get("applications", {})
    for app_id, app_data in apps.items():
        if "scan_counter" not in app_data:
            app_data["scan_counter"] = 0

    return state


def migrate_v2_to_v3(state: dict) -> dict:
    """Public entry point for v2→v3 migration (remove scan-duplicate entries)."""
    return _migrate_v2_to_v3(state)


def _is_uuid(s: str) -> bool:
    """Return True if *s* looks like a UUID (8-4-4-4-12 hex)."""
    import re

    return bool(
        re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
            s,
            re.IGNORECASE,
        )
    )


def _migrate_v2_to_v3(state: dict) -> dict:
    """Remove spurious duplicate application entries created by the 1.3→1.4+ scan.

    After the v1→v2 migration the first scan would create a second entry for
    every app whose existing id was a UUID, keying the new entry by the
    desktop-file stem (e.g. ``"PrismLauncher-Linux-x86_64"``).  Both entries
    share the same ``exec`` value.  The stem-keyed entry is the duplicate;
    the UUID-keyed entry is authoritative (it carries the user's folder and
    sort position).

    Strategy:
    1. Build a map of exec → list[uuid_key] for all UUID-keyed apps.
    2. For every non-UUID-keyed app, if its exec matches a UUID-keyed app:
       - Copy ``icon``/``icon_name`` to the UUID entry if it lacks them.
       - Delete the non-UUID entry.
    3. Also set ``desktop_id`` on the UUID entry to the stem id so future
       scans match correctly without creating another duplicate.
    """
    apps: dict = state.get("applications", {})

    # exec → [uuid_key, ...]
    exec_to_uuid: dict[str, list[str]] = {}
    for key, data in apps.items():
        if _is_uuid(key):
            exec_val = data.get("exec") if isinstance(data, dict) else None
            if exec_val:
                exec_to_uuid.setdefault(exec_val, []).append(key)

    to_delete: list[str] = []
    for key, data in apps.items():
        if _is_uuid(key) or not isinstance(data, dict):
            continue
        exec_val = data.get("exec")
        if not exec_val:
            continue
        uuid_keys = exec_to_uuid.get(exec_val, [])
        if not uuid_keys:
            continue
        # Pick the UUID entry with the lowest sort_id (most likely the original)
        uuid_key = min(uuid_keys, key=lambda k: apps[k].get("sortId", 0))
        uuid_entry = apps[uuid_key]
        # Backfill icon data if the UUID entry is missing it
        if not uuid_entry.get("icon") and data.get("icon"):
            uuid_entry["icon"] = data["icon"]
        if not uuid_entry.get("icon_name") and data.get("icon_name"):
            uuid_entry["icon_name"] = data["icon_name"]
        # Record desktop_id so future scans won't miss
        if not uuid_entry.get("desktop_id"):
            uuid_entry["desktop_id"] = key  # stem id IS the desktop_id
        to_delete.append(key)
        logger.info("v2→v3 migration: removed duplicate entry %r (kept %r)", key, uuid_key)

    for key in to_delete:
        del apps[key]

    # Also clean up any folder app_id lists that reference the deleted stems
    for folder in state.get("folders", {}).values():
        app_ids = folder.get("app_ids") or folder.get("appIds") or []
        folder_key = "app_ids" if "app_ids" in folder else "appIds"
        folder[folder_key] = [aid for aid in app_ids if aid not in to_delete]

    return state
