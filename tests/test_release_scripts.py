"""Shell-level tests for check-version.sh and release-lib.sh (no Docker needed)."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "packaging" / "scripts"


def _bash(cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)


def _fake_repo(tmp_path: Path, deb: str, spec: str) -> Path:
    (tmp_path / "packaging" / "debian").mkdir(parents=True)
    (tmp_path / "packaging" / "specs").mkdir(parents=True)
    (tmp_path / "packaging" / "debian" / "changelog").write_text(
        f"linxpad ({deb}) unstable; urgency=medium\n\n  * x\n"
    )
    (tmp_path / "packaging" / "specs" / "linxpad.spec").write_text(
        f"Name: linxpad\nVersion:        {spec}\n\n%changelog\n"
        f"* Mon Jan 01 2024 A <a@b.c> - {spec}\n- x\n"
    )
    return tmp_path


def _check(repo: Path, version: str) -> subprocess.CompletedProcess:
    return _bash(
        f'REPO_ROOT="{repo}"; source "{SCRIPTS}/check-version.sh"; '
        f'check_version "{version}"'
    )


def test_check_version_match(tmp_path):
    r = _check(_fake_repo(tmp_path, "2.0.0", "2.0.0"), "2.0.0")
    assert r.returncode == 0


def test_check_version_changelog_mismatch(tmp_path):
    r = _check(_fake_repo(tmp_path, "1.9.0", "2.0.0"), "2.0.0")
    assert r.returncode == 1
    out = r.stdout + r.stderr
    assert "2.0.0" in out and "1.9.0" in out


def test_check_version_spec_mismatch(tmp_path):
    r = _check(_fake_repo(tmp_path, "2.0.0", "1.8.0"), "2.0.0")
    assert r.returncode == 1
    out = r.stdout + r.stderr
    assert "2.0.0" in out and "1.8.0" in out


def test_check_version_real_repo_consistent():
    pyproject = (ROOT / "pyproject.toml").read_text()
    version = next(
        ln.split('"')[1] for ln in pyproject.splitlines() if ln.startswith("version")
    )
    assert _check(ROOT, version).returncode == 0


def _aggregate(codes: list[int]) -> subprocess.CompletedProcess:
    steps = "true; " + "".join(
        f'record_result "step{i}" {c}; ' for i, c in enumerate(codes)
    )
    return _bash(
        'ok(){ echo "ok $1"; }; warn(){ echo "warn $1"; }; fail(){ echo "fail $1"; }; '
        f'source "{SCRIPTS}/release-lib.sh"; {steps}finish_release'
    )


@pytest.mark.parametrize(
    "codes,expected_rc,failed",
    [
        ([], 0, []),
        ([0, 0], 0, []),
        ([2, 2], 0, []),
        ([0, 2], 0, []),
        ([1], 1, ["step0"]),
        ([0, 2, 1, 3], 1, ["step2", "step3"]),
        ([127, 0], 1, ["step0"]),
    ],
)
def test_failed_aggregation(codes, expected_rc, failed):
    r = _aggregate(codes)
    assert r.returncode == expected_rc
    for name in failed:
        assert f"- {name}" in r.stdout
    for i in range(len(codes)):
        if f"step{i}" not in failed:
            assert f"- step{i}" not in r.stdout
