## What's new in v1.6.0
### Search
- **File search runs off the UI thread** — results stream in from a worker thread, a new query cancels the previous one, and hidden files are skipped.
- **Web search URL gate** — web search results are only opened after URL validation.
- **Search views** — fixes to result rows, section headers and inline titles.

### Application discovery
- **XDG-compliant scanning** — application directories are scanned in XDG priority order without duplicates. `Hidden`, `OnlyShowIn`, `NotShowIn` and `TryExec` are honoured.
- **Localized names** — `Name[...]` entries are chosen from the user's locale, most specific first.
- **Stable launch identity** — apps are identified by their desktop file ID, so renamed or updated entries keep their position and folder membership.
- **Faster watcher and single-instance check** — the instance check runs before any slow startup work.

### Configuration safety
- A corrupt config file is preserved instead of overwritten, and load and migration errors are recorded per setting.
- `save()` reports success or failure to the caller.

### Icons
- **Icon theme detection** — GNOME, MATE, Cinnamon, XFCE and KDE themes are detected, with `hicolor` as the fallback.
- **Three-level icon cache** — lookups, directory indexes and scaled pixmaps are cached. Indexes refresh when a directory changes.

### Launching
- Child processes start detached with the host environment, so AppImage `LD_LIBRARY_PATH` no longer leaks into launched apps.

### Installation and packaging
- The installer no longer passes `--break-system-packages` to pip without consent. It asks interactively, or exits with status 1 under `--non-interactive`.
- `uninstall` removes more installed files.
- The Debian package now depends on `libgtk-3-bin`, and the RPM on `gtk3`.
- `linxpad-glow.png` is now a regular file in the RPM, not a `%ghost` entry.
- The Debian and RPM maintainer address is corrected.
- Arch PKGBUILD, AppImage build and checksum verification are stricter, and `make release` checks that all version files match.
- The desktop entry is consistent between the Makefile and packages.
- CI validates packaging and runs a Python version matrix.
- The installer and Arch package now require PyQt6 SVG support (`qt6-svg` on Arch). Without it, SVG icons fall back to generated letter icons.

---
**Full changelog:** https://github.com/apapamarkou/linxpad/compare/v1.5.0...v1.6.0
