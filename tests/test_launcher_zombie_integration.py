"""Integration test: launched processes are reaped, not left as zombies (Requirements 5.3)."""
import subprocess
import time

import pytest

from linxpad.services import launcher as launcher_mod
from linxpad.services.launcher import ApplicationLauncher


def _ps_state(pid: int) -> str:
    out = subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True
    )
    return out.stdout.strip()


@pytest.mark.parametrize("runtime", ["0.5", "0"])
def test_launched_process_does_not_become_zombie(tmp_path, monkeypatch, runtime):
    fake = tmp_path / "gtk-launch"
    fake.write_text(f"#!/bin/sh\nsleep {runtime}\nexit 0\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")

    procs = []
    real_popen = subprocess.Popen

    def spy(*args, **kwargs):
        p = real_popen(*args, **kwargs)
        procs.append(p)
        return p

    monkeypatch.setattr(launcher_mod.subprocess, "Popen", spy)

    ok, err = ApplicationLauncher.launch("fake.desktop")
    assert ok, err
    assert len(procs) == 1
    pid = procs[0].pid

    deadline = time.time() + 5
    while time.time() < deadline and procs[0].poll() is None:
        time.sleep(0.05)
    time.sleep(0.3)  # allow reaper thread to run

    assert not _ps_state(pid).startswith("Z"), "launched process is a zombie"
