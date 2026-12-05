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

import json
import logging
import os
import shutil
from datetime import datetime, timezone

from ..models import Application, Folder
from ..utils.migration import STATE_VERSION, CorruptStateError, migrate_state

logger = logging.getLogger(__name__)

CONFIG_DIR = os.path.expanduser("~/.config/linxpad")
CONFIG_FILE = os.path.join(CONFIG_DIR, "apps.json")


class ConfigService:
    def __init__(self, config_file: str = CONFIG_FILE):
        self.config_file = config_file
        os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
        self._last_migration_error: str | None = None
        self._extra: dict = {}
        self.corrupt_backup_path: str | None = None
        self.last_save_error: str | None = None
        self.last_load_error: str | None = None
        self._save_blocked = False

    @property
    def last_migration_error(self) -> str | None:
        """Returns the last migration error message if any."""
        return self._last_migration_error

    def _preserve_corrupt(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest = f"{self.config_file}.corrupt-{stamp}"
        try:
            shutil.copy2(self.config_file, dest)
        except Exception as e:
            self._save_blocked = True
            self.last_save_error = f"Could not back up corrupt config file: {e}"
            logger.error(self.last_save_error)
            return
        self.corrupt_backup_path = dest
        logger.warning(f"Corrupt config file preserved at {dest}")

    def load(self) -> tuple[dict[str, Application], dict[str, Folder]]:
        if not os.path.exists(self.config_file):
            return {}, {}

        self._last_migration_error = None
        self.last_load_error = None
        try:
            raw = migrate_state(self.config_file)
        except Exception as e:
            self._last_migration_error = str(e)
            logger.error(f"Migration failed: {e}")
            if isinstance(e, CorruptStateError):
                self._preserve_corrupt()
            return {}, {}

        if raw is None:
            return {}, {}

        self._extra = {
            k: v for k, v in raw.items() if k not in ("version", "applications", "folders")
        }
        apps: dict[str, Application] = {}
        folders: dict[str, Folder] = {}
        for section, cls, out in (
            ("applications", Application, apps),
            ("folders", Folder, folders),
        ):
            entries = raw.get(section, {})
            if not isinstance(entries, dict):
                self._record_load_error(section, "-", TypeError("section is not an object"))
                continue
            for key, value in entries.items():
                try:
                    out[key] = cls.from_dict(value)
                except Exception as e:
                    self._record_load_error(section, key, e)
        return apps, folders

    def _record_load_error(self, section: str, key: str, err: Exception) -> None:
        msg = f"{section}:{key}: {err}"
        self.last_load_error = msg
        self._last_migration_error = msg
        logger.error(f"Failed to load entry {msg}")

    def save(self, apps: dict[str, Application], folders: dict[str, Folder]) -> bool:
        if self._save_blocked:
            return False
        tmp = self.config_file + ".tmp"
        try:
            data = {
                **self._extra,
                "version": STATE_VERSION,
                "applications": {k: v.to_dict() for k, v in apps.items()},
                "folders": {k: v.to_dict() for k, v in folders.items()},
            }
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.config_file)
        except Exception as e:
            self.last_save_error = str(e)
            logger.exception("Failed to save config")
            return False
        self.last_save_error = None
        return True

    def is_empty(self) -> bool:
        return not os.path.exists(self.config_file)
