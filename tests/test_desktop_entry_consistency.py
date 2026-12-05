"""Static checks that `make install` uses the committed desktop entry.

**Validates: Requirements 16.1, 16.2, 16.3**
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAKEFILE = (ROOT / "Makefile").read_text()
DESKTOP_FILE = ROOT / "packaging" / "specs" / "linxpad.desktop"


def _install_recipe() -> str:
    start = MAKEFILE.index("\ninstall:")
    end = MAKEFILE.index("\nuninstall:")
    return MAKEFILE[start:end]


def test_makefile_installs_committed_desktop_file():
    recipe = _install_recipe()
    assert "packaging/specs/linxpad.desktop" in recipe
    assert "install -Dm644" in recipe


def test_makefile_does_not_generate_desktop_entry():
    recipe = _install_recipe()
    assert "printf" not in recipe
    assert "[Desktop Entry]" not in recipe


def test_startup_wm_class_is_lowercase_linxpad():
    lines = DESKTOP_FILE.read_text().splitlines()
    assert "StartupWMClass=linxpad" in lines
    assert not any(
        line.startswith("StartupWMClass=") and line != "StartupWMClass=linxpad"
        for line in lines
    )


def test_main_sets_desktop_file_name():
    src = (ROOT / "src" / "linxpad" / "main.py").read_text()
    assert 'setDesktopFileName("linxpad")' in src
