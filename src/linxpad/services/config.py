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

from ..models import Application, Folder
from ..utils.migration import STATE_VERSION, migrate_state

logger = logging.getLogger(__name__)

CONFIG_DIR = os.path.expanduser("~/.config/linxpad")
CONFIG_FILE = os.path.join(CONFIG_DIR, "apps.json")


class ConfigService:
    def __init__(self, config_file: str = CONFIG_FILE):
        self.config_file = config_file
        os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
        self._last_migration_error: str | None = None
        self._extra: dict = {}

    @property
    def last_migration_error(self) -> str | None:
        """Returns the last migration error message if any."""
        return self._last_migration_error

    def load(self) -> tuple[dict[str, Application], dict[str, Folder]]:
        if not os.path.exists(self.config_file):
            return {}, {}

        self._last_migration_error = None
        try:
            raw = migrate_state(self.config_file)
        except Exception as e:
            self._last_migration_error = str(e)
            logger.error(f"Migration failed: {e}")
            return {}, {}

        if raw is None:
            return {}, {}

        self._extra = {
            k: v for k, v in raw.items() if k not in ("version", "applications", "folders")
        }
        try:
            apps = {k: Application.from_dict(v) for k, v in raw.get("applications", {}).items()}
            folders = {k: Folder.from_dict(v) for k, v in raw.get("folders", {}).items()}
            return apps, folders
        except Exception:
            logger.exception("Failed to load config")
            return {}, {}

    def save(self, apps: dict[str, Application], folders: dict[str, Folder]) -> None:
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
        except Exception:
            logger.exception("Failed to save config")

    def is_empty(self) -> bool:
        return not os.path.exists(self.config_file)
