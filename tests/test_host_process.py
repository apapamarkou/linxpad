from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.services.host_process import host_env, spawn_detached

_val = st.text(alphabet="abc:/_-.", max_size=12)
_other = st.dictionaries(
    st.text(alphabet="ABCXYZ_", min_size=1, max_size=6).filter(
        lambda k: k not in {"APPDIR", "PATH_ORIG", "LD_LIBRARY_PATH", "PATH"}
    ),
    _val,
    max_size=5,
)


@st.composite
def _environments(draw):
    env = dict(draw(_other))
    for key in ("APPDIR", "PATH_ORIG", "LD_LIBRARY_PATH", "PATH"):
        if draw(st.booleans()):
            env[key] = draw(_val)
    return env


# Feature: linxpad-review-fixes-round-2, Property 6: Host environment
# **Validates: Requirements 9.1**
@settings(max_examples=100)
@given(env=_environments())
def test_host_env_property(env):
    original = dict(env)
    result = host_env(env)
    assert env == original
    assert "LD_LIBRARY_PATH" not in result
    assert not {"ARGV0", "APPIMAGE", "APPDIR", "OWD"} & result.keys()
    expected = {
        k: v for k, v in env.items() if k not in ("LD_LIBRARY_PATH", "PATH", "APPDIR")
    }
    if "APPDIR" in env:
        assert result["PATH"] == (env.get("PATH_ORIG") or env.get("PATH", ""))
    elif "PATH" in env:
        expected["PATH"] = env["PATH"]
    got = {k: v for k, v in result.items() if k != "PATH"} if "APPDIR" in env else result
    if "APPDIR" in env:
        assert got == expected
    else:
        assert result == expected


# **Validates: Requirements 9.3**
def test_spawn_detached_reaps_child():
    import os
    import subprocess
    import time

    assert spawn_detached(["true"]) is True
    deadline = time.time() + 5
    while time.time() < deadline:
        out = subprocess.run(
            ["ps", "-o", "pid=,stat=", "--ppid", str(os.getpid())],
            capture_output=True,
            text=True,
        ).stdout
        if not any(line.split()[1].startswith("Z") for line in out.splitlines() if line.split()):
            return
        time.sleep(0.05)
    raise AssertionError(f"defunct child remains:\n{out}")


# **Validates: Requirements 9.4**
def test_spawn_detached_logs_warning_on_failure(monkeypatch, caplog):
    import logging
    import subprocess

    def boom(*a, **k):
        raise OSError("nope")

    monkeypatch.setattr(subprocess, "Popen", boom)
    with caplog.at_level(logging.WARNING, logger="linxpad.services.host_process"):
        assert spawn_detached(["x"]) is False
    assert any(r.levelno == logging.WARNING for r in caplog.records)
