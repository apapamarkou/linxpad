"""Unit tests for ApplicationLauncher.check_dependencies."""

import logging
import subprocess
from unittest.mock import MagicMock, patch

from linxpad.services.launcher import ApplicationLauncher

APP_ID = "org.example.App.desktop"


def test_check_dependencies_missing_gtk_launch():
    with patch("linxpad.services.launcher.shutil.which", return_value=None):
        ok, msg = ApplicationLauncher.check_dependencies()
    assert ok is False
    assert msg == "gtk-launch not found. Install gtk3 package."


def test_check_dependencies_gtk_launch_present():
    with patch(
        "linxpad.services.launcher.shutil.which", return_value="/usr/bin/gtk-launch"
    ) as which:
        ok, msg = ApplicationLauncher.check_dependencies()
    which.assert_called_once_with("gtk-launch")
    assert ok is True
    assert msg == ""


# --- Launch error handling (Requirements 5.4) ---


def test_launch_file_not_found_returns_error_and_logs(caplog):
    with (
        patch("linxpad.services.launcher.subprocess.Popen", side_effect=FileNotFoundError),
        caplog.at_level(logging.ERROR, logger="linxpad.services.launcher"),
    ):
        success, msg = ApplicationLauncher.launch(APP_ID)
    assert success is False
    assert msg == "gtk-launch not found"
    assert any(r.levelno == logging.ERROR and APP_ID in r.getMessage() for r in caplog.records)


def test_launch_nonzero_exit_returns_stderr_and_logs(caplog):
    proc = MagicMock()
    proc.wait.return_value = 1
    proc.stderr.read.return_value = b"No such application\n"
    with (
        patch("linxpad.services.launcher.subprocess.Popen", return_value=proc) as popen,
        caplog.at_level(logging.ERROR, logger="linxpad.services.launcher"),
    ):
        success, msg = ApplicationLauncher.launch(APP_ID)
    assert popen.call_args.args[0] == ["gtk-launch", APP_ID]
    assert popen.call_args.kwargs["start_new_session"] is True
    proc.wait.assert_called_once_with(timeout=0.1)
    assert success is False
    assert "No such application" in msg
    text = " ".join(r.getMessage() for r in caplog.records)
    assert APP_ID in text and "No such application" in text


def test_launch_unexpected_exception_returns_error_and_logs(caplog):
    with (
        patch("linxpad.services.launcher.subprocess.Popen", side_effect=OSError("boom")),
        caplog.at_level(logging.ERROR, logger="linxpad.services.launcher"),
    ):
        success, msg = ApplicationLauncher.launch(APP_ID)
    assert success is False
    assert "boom" in msg
    assert any(APP_ID in r.getMessage() for r in caplog.records)


def test_launch_still_running_after_timeout_succeeds():
    proc = MagicMock()
    proc.wait.side_effect = subprocess.TimeoutExpired(cmd="gtk-launch", timeout=0.1)
    with patch("linxpad.services.launcher.subprocess.Popen", return_value=proc):
        assert ApplicationLauncher.launch(APP_ID) == (True, "")


def test_launch_passes_single_argv_element_without_shell():
    proc = MagicMock()
    proc.wait.return_value = 0
    weird = "evil.desktop; rm -rf / $(x)"
    with patch("linxpad.services.launcher.subprocess.Popen", return_value=proc) as popen:
        ApplicationLauncher.launch(weird)
    assert popen.call_args.args[0] == ["gtk-launch", weird]
    assert not popen.call_args.kwargs.get("shell", False)
