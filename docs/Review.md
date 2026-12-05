I reviewed LinxPad, a PyQt6 fullscreen app launcher for Linux (v1.5.0, about 4,300 lines of source). The 154 tests pass (1 skipped, 1 unexpected pass), and `ruff` and `black` are clean. I read most of the source, including the core state, services, main window, grid, drag handling, search, settings and installer. I skimmed `folder_view`, the smaller row components and `theme`, and I couldn't run the GUI itself. The zip has no `packaging/` or `docs/` directories, so I couldn't review those or the build scripts the Makefile and installer reference.

## What's good
- `LauncherState` has no Qt dependency, so the layering is clean and the core logic is testable.
- Config and settings writes are atomic (temp file, fsync, `os.replace`).
- The code is defensive: parsing failures are logged rather than fatal, and watcher events are debounced.

## Bugs worth fixing first

1. **Uninstalled apps never disappear.**
   - Removal needs 3 consecutive scans in the same process, and the counter is in memory only. I ran a probe: the app vanishes only after the third scan, and with a fresh process per scan (the `--rescan` CLI, or restarting the launcher) it never goes.
   - The stale tile then fails silently when clicked.
   - When an app inside a folder is removed, the folder keeps the dangling ID until restart. `apply_scan_results` also calls `_compact_page_of(app.sort_id)` with a folder-local `sort_id`, so it compacts the wrong page.

2. **The detected icon theme is overwritten.**
   - `main()` calls `set_icon_theme(detected)`, then `LauncherWindow._setup_icon_theme()` hardcodes `QIcon.setThemeName("breeze-dark")`. That undoes the theme-following work.
   - The tests in `test_icon_theme_follow.py` exercise the helpers in isolation, so they can't catch it.
   - The same method also adds every theme directory as a search path, which isn't what Qt expects.

3. **Search can freeze the UI.**
   - `search_home` walks all of `~` synchronously on the UI thread. A query with few matches traverses everything, including network mounts.
   - Any query over 8 characters is automatically sent to DuckDuckGo after 1.5 seconds, with no setting to turn it off. That is a privacy issue.
   - `WebSearchController.cancel()` calls `QThread.quit()`, which does nothing for a thread with an overridden `run()`. The controller also drops its reference to a running thread, which can crash with "QThread: Destroyed while thread is still running". A stale worker can also deliver old results under a new query's header.

4. **Opening and closing Settings changes your config.**
   - It always saves and restarts via `os.execv`, even when nothing changed.
   - The transparency slider clamps to 50–90 on load but allows up to 100, so the default of 95 silently becomes 90.
   - The cols and rows sliders (5–12, 2–6) are narrower than the values the settings parser accepts (1–16, 1–10), so hand-edited values get changed too.

## Medium

- **Launching apps:**
  - `gtk-launch` isn't a declared dependency, and errors are swallowed (`except Exception: pass`).
  - `Popen` children are never reaped, so zombies accumulate in a long-lived process.
  - The launch code is duplicated in three places.
- **`.desktop` scanning:**
  - Dedupe by (name, filename) means the system copy beats a user override in `~/.local`, which is the reverse of the XDG spec.
  - `Hidden`, `OnlyShowIn`, `NotShowIn` and `TryExec` are ignored.
  - The scanner reads Flatpak directories that the watcher doesn't watch.
  - The `exec` field actually holds the desktop-file ID, which is misleading.
  - Tile identity is (name, file), so a renamed app loses its position.
- **Performance:**
  - `IconResolver._find` does an `os.walk` over the icon trees for every uncached icon.
  - Theme priority only breaks ties after size, so the detected theme barely matters.
  - Every `refresh_display` rebuilds all scenes and re-scales the pixmaps with no cache.
- **Startup latency:** `linxpad` is the toggle command, but it runs `gsettings` (up to 2 seconds) and creates a `QApplication` before checking for a running instance. `SingleInstance` also uses a blocking `recv` on accepted sockets, so a client that connects and sends nothing can freeze the UI, and it "fails open" if the bind fails.
- **`keep-previous-state=no` is only partly honoured.** Esc and background clicks call `hide()` directly, and folder navigation is never reset.
- **`trigger_rescan` drops events** that arrive while a scan is already running.

## Minor
- Dead code: `_launch_cmd`, the `slots_needed = 1 if … else 1` expression, and the `anim_ended` lambda.
- The settings template is duplicated and still titled "Full Screen Launcher"; settings files are read and written without an explicit encoding.
- Event handlers are monkeypatched on instances (`central.resizeEvent = …`).
- In `install`, `die` is called before it's defined. `uninstall` ignores `--global` installs, and `make install` puts icons in a different path than the installer, so `make uninstall` misses them.
- The test file has a stale `xfail` that now passes. Compiled `.pyc` files are in the archive, and the author email is a placeholder.

## Test gaps
There are no tests for `window.py`, `SearchView` and `SearchService`, `SettingsView` and `UISettings`, `SingleInstance`, `websearch`, `filesearch`, or `main`. Most of the bugs above live in those modules.
