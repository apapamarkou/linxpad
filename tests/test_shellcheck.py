"""Regression: shellcheck -S error reports nothing on install/packaging scripts."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not installed")
def test_shellcheck_zero_findings():
    files = [ROOT / "install", ROOT / "uninstall"]
    files += sorted((ROOT / "packaging/scripts").glob("*.sh"))
    files += sorted((ROOT / "packaging/tests").glob("*.sh"))
    files = [str(f) for f in files if f.exists()]
    result = subprocess.run(
        ["shellcheck", "-S", "error", *files], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
