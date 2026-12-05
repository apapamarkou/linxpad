"""Tests for verify_checksum in packaging/scripts/verify-checksum.sh.

Validates: Requirements 14.2, 14.3
"""

import hashlib
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "packaging" / "scripts" / "verify-checksum.sh"


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", 'source "$1"; shift; verify_checksum "$@"', "_", str(SCRIPT), *args],
        capture_output=True,
        text=True,
    )


def _make_file(tmp_path: Path) -> tuple[Path, str]:
    f = tmp_path / "artifact.bin"
    f.write_bytes(b"linxpad checksum test")
    return f, hashlib.sha256(f.read_bytes()).hexdigest()


def test_matching_checksum_returns_zero(tmp_path):
    f, digest = _make_file(tmp_path)
    assert _run(str(f), digest).returncode == 0


def test_wrong_checksum_returns_nonzero(tmp_path):
    f, _ = _make_file(tmp_path)
    r = _run(str(f), "0" * 64)
    assert r.returncode != 0
    assert "mismatch" in r.stderr


def test_missing_file_returns_nonzero(tmp_path):
    r = _run(str(tmp_path / "nope"), "0" * 64)
    assert r.returncode != 0
    assert "not found" in r.stderr


def test_missing_args_return_nonzero(tmp_path):
    f, _ = _make_file(tmp_path)
    assert _run().returncode != 0
    assert _run(str(f)).returncode != 0
