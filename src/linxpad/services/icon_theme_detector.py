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

import configparser
import logging
import os
import subprocess

logger = logging.getLogger(__name__)

FALLBACK_THEME = "hicolor"
_TIMEOUT = 2


class IconThemeDetector:
    SUPPORTED_DES = ["KDE", "GNOME", "XFCE", "MATE", "Cinnamon"]

    def detect_theme(self) -> str:
        """Return the system icon theme name, or "hicolor" on any failure."""
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").strip()
        if not desktop:
            logger.warning("XDG_CURRENT_DESKTOP is not set, falling back to hicolor")
            return FALLBACK_THEME

        desktop_lower = desktop.lower()
        queries = (
            (("gnome", "ubuntu"), self._query_gnome_theme),
            (("kde", "plasma"), self._query_kde_theme),
            (("xfce",), self._query_xfce_theme),
            (("mate",), self._query_mate_theme),
            (("cinnamon",), self._query_cinnamon_theme),
        )
        recognized = False
        for names, query in queries:
            if any(n in desktop_lower for n in names):
                recognized = True
                try:
                    theme = query()
                except Exception as exc:  # defensive: never break startup
                    logger.warning("Icon theme query failed: %s", exc)
                    theme = ""
                if theme:
                    return theme

        if recognized:
            logger.info("Icon theme query failed for %s, using hicolor", desktop)
        else:
            logger.info("Unrecognized desktop environment: %s, using hicolor", desktop)
        return FALLBACK_THEME

    def _query_gnome_theme(self) -> str:
        return self._query_gsettings("org.gnome.desktop.interface", "icon-theme")

    def _query_mate_theme(self) -> str:
        return self._query_gsettings("org.mate.interface", "icon-theme")

    def _query_cinnamon_theme(self) -> str:
        return self._query_gsettings("org.cinnamon.desktop.interface", "icon-theme")

    def _query_xfce_theme(self) -> str:
        return self._run(["xfconf-query", "-c", "xsettings", "-p", "/Net/IconThemeName"])

    def _query_kde_theme(self) -> str:
        config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        parser = configparser.RawConfigParser(strict=False)
        try:
            parser.read(os.path.join(config_home, "kdeglobals"), encoding="utf-8")
            return parser.get("Icons", "Theme", fallback="").strip()
        except (configparser.Error, OSError, UnicodeDecodeError) as exc:
            logger.debug("Could not read kdeglobals: %s", exc)
            return ""

    def _query_gsettings(self, schema: str, key: str) -> str:
        return self._run(["gsettings", "get", schema, key]).strip("'\"")

    @staticmethod
    def _run(cmd: list) -> str:
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=_TIMEOUT, check=False
            )
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("Command %s failed: %s", cmd[0], exc)
            return ""
        if result.returncode != 0:
            return ""
        return result.stdout.strip()


def detect_theme() -> str:
    return IconThemeDetector().detect_theme()
