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

import logging
import os
import shutil

from .icons import IconResolver

logger = logging.getLogger(__name__)


def application_dirs(environ=os.environ) -> list[str]:
    """Return application directories in XDG priority order, without duplicates."""
    home = os.path.expanduser("~")
    data_home = environ.get("XDG_DATA_HOME") or ""
    if not data_home or not os.path.isabs(data_home):
        data_home = os.path.join(home, ".local", "share")
    data_dirs = environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    candidates = [os.path.join(data_home, "applications")]
    candidates += [
        os.path.join(d, "applications") for d in data_dirs.split(":") if d and os.path.isabs(d)
    ]
    candidates += [
        os.path.join(home, ".local/share/flatpak/exports/share/applications"),
        "/var/lib/flatpak/exports/share/applications",
        "/var/lib/snapd/desktop/applications",
    ]
    result: list[str] = []
    for c in candidates:
        if c not in result:
            result.append(c)
    return result


class DesktopScanner:
    def __init__(self, icon_resolver: IconResolver | None = None):
        self._icons = icon_resolver or IconResolver()
        self._locale_keys_list = self._locale_keys(self._read_locale())

    @staticmethod
    def _read_locale(environ=os.environ) -> str:
        for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
            value = environ.get(var)
            if value:
                return value
        return ""

    @staticmethod
    def _locale_keys(locale: str) -> list[str]:
        """Candidate Name[...] keys, most specific first."""
        if not locale:
            return []
        modifier = ""
        if "@" in locale:
            locale, _, modifier = locale.partition("@")
        locale = locale.split(".", 1)[0]
        if locale in ("", "C", "POSIX"):
            return []
        lang, _, country = locale.partition("_")
        if not lang:
            return []
        keys = []
        if country and modifier:
            keys.append(f"{lang}_{country}@{modifier}")
        if country:
            keys.append(f"{lang}_{country}")
        if modifier:
            keys.append(f"{lang}@{modifier}")
        keys.append(lang)
        return keys

    @staticmethod
    def _pick_name(names: dict, default: str | None, keys: list[str]) -> str | None:
        for key in keys:
            if names.get(key):
                return names[key]
        return default

    def scan(self) -> list[dict]:
        """Return list of app_info dicts from all .desktop files."""
        return self._scan_dirs(application_dirs())

    def _scan_dirs(self, dirs: list) -> list[dict]:
        found, seen = [], set()
        self._icons.begin_scan()
        for d in dirs:
            if not os.path.isdir(d):
                continue
            try:
                for root, _dirs, files in os.walk(d):
                    for fname in files:
                        if not fname.endswith(".desktop"):
                            continue
                        path = os.path.join(root, fname)
                        file_id = self._compute_file_id(path, d)
                        if file_id in seen:
                            continue
                        info = self._parse(path, file_id)
                        if info:
                            found.append(info)
                            seen.add(file_id)
            except PermissionError as e:
                logger.warning("Permission denied accessing directory: %s. Error: %s", d, e)
            except OSError as e:
                logger.error("Error scanning directory %s: %s", d, e)
        return found

    @staticmethod
    def _compute_file_id(path: str, applications_dir: str) -> str:
        """Desktop file ID: path relative to applications dir, '/' -> '-', no '.desktop'."""
        rel = os.path.relpath(path, applications_dir).replace(os.sep, "/")
        file_id = rel.replace("/", "-")
        return file_id.removesuffix(".desktop")

    @staticmethod
    def _split_list(value: str) -> list[str]:
        return [v for v in value.split(";") if v]

    def _should_include(self, entry: dict) -> bool:
        """Apply XDG Hidden/OnlyShowIn/NotShowIn/TryExec rules to raw fields."""
        if str(entry.get("Hidden", "")).lower() in ("true", "1", "yes"):
            return False
        current = [d for d in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if d]
        only = self._split_list(entry.get("OnlyShowIn", ""))
        if "OnlyShowIn" in entry and not any(c in only for c in current):
            return False
        not_in = self._split_list(entry.get("NotShowIn", ""))
        if any(c in not_in for c in current):
            return False
        try_exec = entry.get("TryExec")
        if try_exec and not shutil.which(try_exec):
            return False
        return True

    def _parse(self, filepath: str, file_id: str | None = None) -> dict | None:
        try:
            with open(filepath, encoding="utf-8", errors="ignore") as f:
                content = f.read()
            return self._parse_content(content, os.path.basename(filepath), file_id)
        except Exception:
            logger.debug("Failed to parse %s", filepath, exc_info=True)
        return None

    def _parse_content(
        self, content: str, filename: str, file_id: str | None = None
    ) -> dict | None:
        try:
            name = exec_cmd = icon = comment = None
            no_display = False
            xdg: dict = {}
            names: dict = {}
            in_desktop_entry = False

            for line in content.splitlines():
                line = line.strip()
                if line == "[Desktop Entry]":
                    in_desktop_entry = True
                    continue
                if line.startswith("[") and line != "[Desktop Entry]":
                    if in_desktop_entry:
                        break
                    continue
                if not in_desktop_entry or not line or line.startswith("#") or "=" not in line:
                    continue

                key, _, value = line.partition("=")
                key, value = key.strip(), value.strip()

                if key.startswith("Name[") and key.endswith("]"):
                    names.setdefault(key[5:-1], value)
                elif key == "Name" and not name:
                    name = value
                elif key == "Exec" and not exec_cmd:
                    exec_cmd = value
                elif key == "Icon" and not icon:
                    icon = value
                elif key == "Comment" and not comment:
                    comment = value
                elif key == "NoDisplay":
                    no_display = value.lower() in ("true", "1", "yes")
                elif key in ("Hidden", "OnlyShowIn", "NotShowIn", "TryExec"):
                    xdg.setdefault(key, value)
                elif key == "Type" and value != "Application":
                    return None

            name = self._pick_name(names, name, self._locale_keys_list)
            if name and exec_cmd and not no_display and self._should_include(xdg):
                return {
                    "id": file_id or filename.removesuffix(".desktop"),
                    "name": name,
                    "exec": filename,
                    "icon": self._icons.resolve(icon),
                    "icon_name": icon,
                    "comment": comment,
                }
        except Exception:
            logger.debug("Failed to parse content for %s", filename, exc_info=True)
        return None
