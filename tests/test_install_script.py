"""Tests for the ./install PEP 668 handling (fake Python and stub pip3, no real installs)."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install"
FLAG = "--break-system-packages"


def _stub(path: Path, body: str) -> None:
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)


def _env(tmp_path: Path, externally_managed: bool) -> tuple[dict, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    log = tmp_path / "pip-args.txt"
    # Fake python3: everything succeeds, except the EXTERNALLY-MANAGED probe.
    rc = 0 if externally_managed else 1
    _stub(
        bin_dir / "python3",
        f'case "$*" in *EXTERNALLY-MANAGED*) exit {rc};; esac; exit 0',
    )
    _stub(bin_dir / "pip3", f'echo "$*" >> "{log}"')
    for name in ("gtk-launch", "gtk-update-icon-cache", "update-desktop-database"):
        _stub(bin_dir / name, "exit 0")
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(home), "TERM": "dumb"}
    return env, log


def _run(tmp_path, args, stdin="", externally_managed=True):
    env, log = _env(tmp_path, externally_managed)
    r = subprocess.run(
        ["bash", str(INSTALL), *args],
        capture_output=True,
        text=True,
        input=stdin,
        env=env,
        timeout=60,
    )
    pip_calls = log.read_text().splitlines() if log.exists() else []
    return r, pip_calls


def test_no_flag_when_not_externally_managed(tmp_path):
    r, calls = _run(tmp_path, ["--non-interactive"], externally_managed=False)
    assert r.returncode == 0, r.stderr
    assert len(calls) == 1 and FLAG not in calls[0]


def test_prompt_yes_adds_flag(tmp_path):
    r, calls = _run(tmp_path, [], stdin="y\n")
    assert r.returncode == 0, r.stderr
    # bash only echoes the read -p prompt on a tty, so check the warning instead.
    assert "externally managed" in r.stdout + r.stderr
    assert len(calls) == 1 and FLAG in calls[0]


@pytest.mark.parametrize("answer", ["n\n", "\n", ""])
def test_prompt_no_or_default_aborts_without_pip(tmp_path, answer):
    r, calls = _run(tmp_path, [], stdin=answer)
    assert r.returncode == 1
    assert calls == []


def test_non_interactive_exits_1_with_instructions(tmp_path):
    r, calls = _run(tmp_path, ["--non-interactive"])
    assert r.returncode == 1
    assert FLAG in r.stderr and "externally managed" in r.stderr
    assert calls == []


def test_option_passes_flag_without_prompt(tmp_path):
    r, calls = _run(tmp_path, [FLAG], stdin="")
    assert r.returncode == 0, r.stderr
    assert "[y/N]" not in r.stdout + r.stderr
    assert len(calls) == 1 and FLAG in calls[0]


def test_option_with_non_interactive_passes_flag(tmp_path):
    r, calls = _run(tmp_path, ["--non-interactive", FLAG])
    assert r.returncode == 0, r.stderr
    assert len(calls) == 1 and FLAG in calls[0]


def test_tarball_test_script_passes_option():
    text = (ROOT / "packaging" / "tests" / "test-tarball.sh").read_text()
    assert f"install --non-interactive {FLAG}" in text
