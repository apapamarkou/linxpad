"""Shared pytest configuration.

Property-based test determinism (Requirements 13.10, 13.12-13.14)
-----------------------------------------------------------------
* CI (``CI``, ``GITHUB_ACTIONS`` or ``GITLAB_CI`` set): profile ``ci`` with a
  fixed Hypothesis seed (42), so runs are reproducible.
* Local: profile ``dev`` with a random seed for broader coverage.
* On failure the seed is printed in the terminal summary, and Hypothesis
  prints a ``@reproduce_failure`` blob (``print_blob=True``).

Reproducing a failure:
    pytest --hypothesis-seed=<seed> tests/test_x.py
or paste the printed ``@reproduce_failure(...)`` decorator onto the test.
Override the profile with ``HYPOTHESIS_PROFILE=ci|dev``.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication([])


import pytest  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    return _app


from hypothesis import HealthCheck, settings  # noqa: E402

CI_SEED = 42
_CI_VARS = ("CI", "GITHUB_ACTIONS", "GITLAB_CI")


def is_ci() -> bool:
    return any(os.environ.get(v, "").strip().lower() not in ("", "0", "false") for v in _CI_VARS)


settings.register_profile(
    "ci",
    max_examples=100,
    deadline=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "dev",
    max_examples=50,
    deadline=1000,
    print_blob=True,
)
_profile = os.environ.get("HYPOTHESIS_PROFILE") or ("ci" if is_ci() else "dev")
settings.load_profile(_profile)

_used_seed = None


def pytest_configure(config):
    global _used_seed
    opt = getattr(config.option, "hypothesis_seed", None)
    if opt is None and _profile == "ci":
        config.option.hypothesis_seed = CI_SEED
        opt = CI_SEED
    _used_seed = opt


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if terminalreporter.stats.get("failed"):
        seed = (
            _used_seed
            if _used_seed is not None
            else "random (see @seed/@reproduce_failure output above)"
        )
        terminalreporter.write_line(
            f"Hypothesis profile={_profile} seed={seed}; reproduce with --hypothesis-seed=<seed>"
        )
