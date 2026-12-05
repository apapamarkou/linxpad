#!/usr/bin/env python3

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
import signal
import sys

if __name__ == "__main__" and __package__ is None:
    import os

    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
    __package__ = "linxpad"

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from .core import LauncherState, ScannerWorker
from .services import ConfigService, DesktopScanner, DesktopWatcher, IconResolver, UISettings
from .services.icons import detect_icon_theme
from .services.launcher import ApplicationLauncher
from .ui import LauncherWindow
from .ui.components.icon_utils import set_icon_theme
from .utils import SingleInstance
from .utils.single_instance import SingleInstanceError

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")


def _rescan() -> None:
    theme = detect_icon_theme()
    icons = IconResolver(detected_theme=theme)
    scanner = DesktopScanner(icons)
    config = ConfigService()
    state = LauncherState(config, scanner, icons)
    state.load()
    results = scanner.scan()
    changed = state.apply_scan_results(results)
    if changed:
        si = SingleInstance()
        si.send_message(b"rescan")


def main() -> None:
    if "--rescan" in sys.argv:
        _rescan()
        return

    # Check for another instance first, before any slow work (gsettings, Qt).
    instance = SingleInstance()
    try:
        primary = instance.is_primary()
    except SingleInstanceError as exc:
        logging.getLogger(__name__).error("Refusing to start: %s", exc)
        sys.exit(1)
    if not primary:
        sys.exit(0)

    theme = detect_icon_theme()

    app = QApplication(sys.argv)
    app.setDesktopFileName("linxpad")
    app.setQuitOnLastWindowClosed(False)
    instance.start_listening()

    set_icon_theme(theme)
    icons = IconResolver(detected_theme=theme)

    deps_ok, deps_error = ApplicationLauncher.check_dependencies()
    if not deps_ok:
        logging.getLogger(__name__).error(deps_error)
        QMessageBox.warning(None, "Linxpad", f"Applications cannot be launched.\n\n{deps_error}")

    scanner = DesktopScanner(icons)
    config = ConfigService()
    settings = UISettings()
    state = LauncherState(config, scanner, icons, page_size=settings.cols * settings.rows)

    state.load()
    backup = config.corrupt_backup_path
    load_error = config.last_load_error
    save_blocked = config._save_blocked
    if backup or load_error or save_blocked:
        parts = ["Linxpad could not fully load your saved settings."]
        if backup:
            parts.append(f"A backup of the unreadable file was saved at: {backup}")
            parts.append("Your previous data was kept in that backup.")
        if load_error:
            parts.append(f"Details: {load_error}")
        if save_blocked:
            parts.append("Saving is disabled to avoid overwriting your data.")
        QMessageBox.warning(None, "Linxpad", "\n\n".join(parts))
    if state.is_first_run():
        state.apply_scan_results(scanner.scan())

    worker = ScannerWorker(scanner)
    window = LauncherWindow(state, worker, settings)
    window.show()

    instance.show_requested.connect(window.show_window)
    instance.rescan_requested.connect(window.trigger_rescan)

    # DesktopWatcher fires from a watchdog background thread.
    # QTimer.singleShot marshals the call onto the Qt main thread,
    # which then starts the ScannerWorker QThread — keeping the UI
    # fully responsive during the scan.
    watcher = DesktopWatcher(on_changed=lambda: QTimer.singleShot(0, window.trigger_rescan))
    watcher.start()

    app.aboutToQuit.connect(watcher.stop)
    app.aboutToQuit.connect(instance.cleanup)

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    sigint_timer = QTimer()
    sigint_timer.start(200)
    sigint_timer.timeout.connect(lambda: None)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
