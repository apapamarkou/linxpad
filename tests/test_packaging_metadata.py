"""Static packaging metadata consistency tests."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMAIL_RE = re.compile(r"<([^<>@\s]+@[^<>\s]+)>")


def _pyproject():
    return tomllib.loads((ROOT / "pyproject.toml").read_text())


def test_maintainer_email_consistent():
    """Validates: Requirements 18.1"""
    py_emails = {a["email"] for a in _pyproject()["project"]["authors"]}
    assert len(py_emails) == 1
    expected = next(iter(py_emails))

    control = (ROOT / "packaging/debian/control").read_text()
    m = re.search(r"^Maintainer:.*$", control, re.M)
    assert m and EMAIL_RE.search(m.group(0)).group(1) == expected

    spec = (ROOT / "packaging/specs/linxpad.spec").read_text()
    spec_emails = set(EMAIL_RE.findall(spec))
    assert spec_emails == {expected}


def test_rpm_changelog_no_placeholder_dates():
    """Validates: Requirements 18.2"""
    spec = (ROOT / "packaging/specs/linxpad.spec").read_text()
    entries = {
        v: d
        for d, v in re.findall(r"^\* (\w{3} \w{3} \d{2} \d{4}) .* - (\S+)$", spec, re.M)
    }
    assert entries["1.1.0"] != entries["1.3.0"]
    assert "Wed Jan 01 2025" not in entries.values()


def test_classifiers_cover_ci_matrix():
    """Validates: Requirements 18.3"""
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    versions = set()
    for m in re.finditer(r"python-version:\s*\[([^\]]*)\]", ci):
        versions |= set(re.findall(r"\d+\.\d+", m.group(1)))
    assert versions
    classifiers = set(_pyproject()["project"]["classifiers"])
    for v in versions:
        assert f"Programming Language :: Python :: {v}" in classifiers
