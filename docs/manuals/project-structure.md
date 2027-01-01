# Project Structure

```
linxpad/
├── install                          # Installer script (git clone + tarball users)
├── uninstall                        # Uninstaller script
├── Makefile                         # Developer workflow targets
├── pyproject.toml                   # Project metadata, dependencies, tool config
├── requirements-dev.txt             # Development dependencies
├── LICENSE
├── README.md
├── .gitignore
├── .dockerignore
│
├── .devcontainer/                   # Dev container definition
│   ├── Dockerfile
│   └── devcontainer.json
│
├── .github/workflows/
│   ├── ci.yml                       # Lint, type check, tests, packaging lint
│   └── build-packages.yml           # Package builds
│
├── src/linxpad/                     # Application source package
│   ├── main.py                      # Entry point — wires all services and launches UI
│   ├── __init__.py
│   │
│   ├── core/                        # Application state and background workers
│   │   ├── __init__.py
│   │   ├── launcher_state.py        # Central state: app list, folders, page layout
│   │   └── scanner_worker.py        # Background thread for desktop file scanning
│   │
│   ├── models/                      # Plain data classes
│   │   ├── __init__.py
│   │   ├── application.py           # Application entry (name, icon, exec, position)
│   │   └── folder.py                # Folder (name, icon, contained app IDs)
│   │
│   ├── services/                    # I/O and system integration
│   │   ├── __init__.py
│   │   ├── config.py                # Reads/writes ~/.config/linxpad/apps.json
│   │   ├── settings.py              # UI settings (grid dimensions, font, transparency), stored in ~/.config/linxpad/settings.conf
│   │   ├── desktop.py               # Scans /usr/share/applications for .desktop files
│   │   ├── desktop_watcher.py       # watchdog-based filesystem watcher for live reload
│   │   ├── icons.py                 # Detects the icon theme, resolves icon names to file paths, caches pixmaps
│   │   ├── icon_theme_detector.py   # Detects the system icon theme for the current desktop
│   │   ├── filesearch.py            # File search backend
│   │   ├── launcher.py              # Launches applications by desktop file ID via gtk-launch
│   │   ├── websearch.py             # Web result scraper and worker
│   │   ├── web_provider.py          # Web search provider constants (name, search URLs)
│   │   ├── search_controller_base.py  # Thread-safe base class for search controllers
│   │   └── host_process.py          # Host env and detached process spawning
│   │
│   ├── ui/                          # All Qt UI code
│   │   ├── __init__.py
│   │   ├── window.py                # Main launcher window (QMainWindow)
│   │   ├── theme.py                 # Colour palette and stylesheet constants
│   │   ├── settings_view.py         # Settings panel widget
│   │   ├── event_filters.py         # Reusable QObject event filters (mouse press, resize)
│   │   │
│   │   ├── graphics/                # QGraphicsScene/QGraphicsView layer
│   │   │   ├── __init__.py
│   │   │   ├── grid_view.py         # QGraphicsView — the main icon grid
│   │   │   ├── page_scene.py        # QGraphicsScene — one page of icons
│   │   │   ├── icon_item.py         # QGraphicsItem — single application icon
│   │   │   ├── drag_handler.py      # Drag-and-drop reordering logic
│   │   │   └── dots_indicator.py    # Page navigation dots widget
│   │   │
│   │   ├── views/                   # Overlay views (search, folder)
│   │   │   ├── __init__.py
│   │   │   ├── search_view.py       # Full-screen search overlay
│   │   │   └── folder_view.py       # Folder contents overlay
│   │   │
│   │   ├── components/              # Reusable UI sub-widgets
│   │   │   ├── __init__.py
│   │   │   ├── search_row.py        # A single result row in search view
│   │   │   ├── web_row.py           # Web search result row
│   │   │   ├── base_row.py          # Base class for result rows
│   │   │   ├── section_header.py    # Section label in search results
│   │   │   ├── inline_title.py      # Editable inline title widget
│   │   │   └── icon_utils.py        # Icon rendering helpers
│   │   │
│   │   └── services/
│   │       ├── __init__.py
│   │       └── search_service.py    # Aggregates app, file, and web search results
│   │
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── migration.py             # State file migration for backward compatibility
│   │   └── single_instance.py       # Unix socket-based single-instance + IPC
│   │
│   └── icons/                       # Bundled application icons
│       ├── linxpad.png
│       └── linxpad-glow.png
│
├── tests/                           # Pytest test suite (headless)
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_application_dirs.py
│   ├── test_application_model.py
│   ├── test_config.py
│   ├── test_config_corrupt_pbt.py
│   ├── test_desktop.py
│   ├── test_desktop_entry_consistency.py
│   ├── test_desktop_file_id.py
│   ├── test_desktop_hidden_filter.py
│   ├── test_desktop_locale.py
│   ├── test_desktop_tryexec.py
│   ├── test_desktop_user_priority.py
│   ├── test_desktop_watcher.py
│   ├── test_desktop_xdg_integration.py
│   ├── test_drag_handler.py
│   ├── test_filesearch.py
│   ├── test_filesearch_bounds_pbt.py
│   ├── test_filesearch_wiring.py
│   ├── test_folder_removal_property.py
│   ├── test_folder_removal_regression.py
│   ├── test_folder_view_inline_title.py
│   ├── test_grid_view.py
│   ├── test_host_process.py
│   ├── test_icon_item.py
│   ├── test_icon_lookup_fixes.py
│   ├── test_icon_performance.py
│   ├── test_icon_resolution_caching.py
│   ├── test_icon_theme_detection.py
│   ├── test_icon_theme_follow.py
│   ├── test_icon_theme_non_overwrite.py
│   ├── test_icon_utils.py
│   ├── test_icons.py
│   ├── test_install_script.py
│   ├── test_launcher.py
│   ├── test_launcher_state.py
│   ├── test_launcher_zombie_integration.py
│   ├── test_main.py
│   ├── test_migration_failure.py
│   ├── test_packaging_metadata.py
│   ├── test_page_scene.py
│   ├── test_release_scripts.py
│   ├── test_rescan.py
│   ├── test_scan_queue.py
│   ├── test_scan_queueing.py
│   ├── test_search_cancellation.py
│   ├── test_search_performance.py
│   ├── test_search_result_validation.py
│   ├── test_search_service.py
│   ├── test_search_thread_lifecycle.py
│   ├── test_search_thread_safety.py
│   ├── test_search_view.py
│   ├── test_settings_validation.py
│   ├── test_settings_view.py
│   ├── test_shellcheck.py
│   ├── test_single_instance.py
│   ├── test_single_instance_optimization.py
│   ├── test_state_reset.py
│   ├── test_ui_settings.py
│   ├── test_uninstalled_app_removal_integration.py
│   ├── test_verify_checksum.py
│   ├── test_web_url_gate.py
│   ├── test_websearch.py
│   ├── test_websearch_privacy.py
│   ├── test_websearch_thread_lifecycle.py
│   └── test_window.py
│
├── docs/                            # Website and documentation
│   ├── index.html                   # Project web page
│   ├── images/                      # Logo, screenshots, distro icons
│   └── manuals/                     # Developer documentation
│       ├── developer-usage.md       # Dev environment setup and workflow
│       ├── packaging-and-testing.md # How to build and test packages
│       ├── release-howto.md         # Step-by-step release process
│       └── project-structure.md     # This file
│
└── packaging/
    ├── distro-versions.conf         # Single source of truth for target versions
    ├── release-note.md              # Release notes
    │
    ├── specs/
    │   ├── linxpad.spec             # RPM spec (used by Fedora + openSUSE builds)
    │   └── linxpad.desktop          # XDG desktop entry file
    │
    ├── debian/
    │   ├── control                  # Debian package metadata and dependencies
    │   ├── rules                    # Debhelper build rules
    │   ├── changelog                # Debian changelog
    │   └── copyright                # Debian copyright file
    │
    ├── scripts/                     # Build and orchestration scripts
    │   ├── build-fedora-rpm.sh      # Builds RPM for a given Fedora version
    │   ├── build-opensuse-rpm.sh    # Builds RPM for openSUSE Tumbleweed/Leap
    │   ├── build-deb.sh             # Builds .deb for Debian or Ubuntu
    │   ├── build-arch-pkgbuild.sh   # Generates PKGBUILD and builds Arch package
    │   ├── build-appimage.sh        # Builds fat AppImage (bundles Python + Qt)
    │   ├── build-tarball.sh         # Builds binary tarball with installer
    │   ├── build-src-tarball.sh     # Builds source tarball via git archive
    │   ├── packages.sh              # Interactive package builder menu
    │   ├── release.sh               # Non-interactive CI release script
    │   ├── test-packages.sh         # Package installation test orchestrator
    │   ├── release-lib.sh           # Shared release functions
    │   ├── check-version.sh         # Checks version consistency
    │   └── verify-checksum.sh       # Verifies download checksums
    │
    ├── tests/                       # Per-format Docker-based install tests
    │   ├── test-fedora-rpm.sh
    │   ├── test-opensuse-rpm.sh
    │   ├── test-deb.sh
    │   ├── test-arch-pkg.sh
    │   ├── test-tarball.sh
    │   └── test-appimage.sh
    │
    ├── vm/                          # VM-based testing on Linux Mint
    │   ├── common.sh
    │   ├── mint-prepare.sh
    │   ├── mint-run.sh
    │   └── vm-usage.md
    │
    └── output/                      # Built packages land here (git-ignored)
        └── arch/                    # Arch packages in a subdirectory
```

## Key design decisions

**`src/` layout** — the package lives under `src/linxpad/` rather than at the root, preventing accidental imports of the source tree when running tests against an installed version.

**QGraphicsScene/QGraphicsView** — the icon grid uses Qt's graphics scene architecture rather than a widget grid. This gives precise control over layout, animation, and drag-and-drop at the cost of more manual geometry management.

**Pre-built wheel pattern** — all Docker build scripts build the wheel on the host first, then mount it into the container. This means containers only need `pip` and the target distro's runtime dependencies — no build tools, no `hatchling`, no internet access inside the container.

**`distro-versions.conf` as single source of truth** — adding a new distro version to the conf file is the only change needed to include it in all build and test runs.

**`import linxpad.core` in tests** — top-level `import linxpad` triggers Qt initialisation, which fails in headless containers. All package install tests import `linxpad.core` instead, which is pure Python.
