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

STATE_VERSION = 2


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
        raise CorruptStateError(
            f"Config file is not a JSON object (got {type(state).__name__})"
        )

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
        state = _migrate_v1_to_v2(state)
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
