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
        v: d for d, v in re.findall(r"^\* (\w{3} \w{3} \d{2} \d{4}) .* - (\S+)$", spec, re.M)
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


def _ci():
    return (ROOT / ".github/workflows/ci.yml").read_text()


def _structure_doc():
    return (ROOT / "docs/manuals/project-structure.md").read_text()


def test_ci_pip_install_has_no_or_fallback():
    """Validates: Requirements 15.1"""
    for line in _ci().splitlines():
        if "pip install" in line:
            assert "||" not in line, line


def test_ci_matrix_covers_311_to_314():
    """Validates: Requirements 15.2"""
    versions = set()
    for m in re.finditer(r"python-version:\s*\[([^\]]*)\]", _ci()):
        versions |= set(re.findall(r"\d+\.\d+", m.group(1)))
    assert {"3.11", "3.12", "3.13", "3.14"} <= versions


def test_classifiers_include_every_matrix_version():
    """Validates: Requirements 15.3"""
    versions = set()
    for m in re.finditer(r"python-version:\s*\[([^\]]*)\]", _ci()):
        versions |= set(re.findall(r"\d+\.\d+", m.group(1)))
    classifiers = set(_pyproject()["project"]["classifiers"])
    assert versions
    for v in versions:
        assert f"Programming Language :: Python :: {v}" in classifiers


def test_ci_runs_mypy_on_src_with_config():
    """Validates: Requirements 15.4"""
    assert re.search(r"run:\s*mypy\s+src/linxpad\b", _ci())
    assert "mypy" in _pyproject()["tool"]


def test_ci_pytest_uses_cov_term_missing():
    """Validates: Requirements 15.5"""
    m = re.search(r"run:\s*(pytest\b.*)", _ci())
    assert m
    assert "--cov" in m.group(1)
    assert "--cov-report=term-missing" in m.group(1)


def test_structure_doc_lists_each_source_file_once():
    """Validates: Requirements 16.1"""
    doc = _structure_doc()
    for path in (ROOT / "src/linxpad").rglob("*.py"):
        if path.name == "__init__.py":
            continue
        count = len(re.findall(rf"[├└]── {re.escape(path.name)}\s", doc))
        assert count == 1, f"{path.name} listed {count} times"


def test_structure_doc_describes_websearch():
    """Validates: Requirements 16.2"""
    line = next((ln for ln in _structure_doc().splitlines() if "websearch.py" in ln), "")
    assert "web result scraper and worker" in line.lower()


def test_structure_doc_lists_host_process():
    """Validates: Requirements 16.3"""
    assert "host_process.py" in _structure_doc()
