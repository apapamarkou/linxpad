"""Unified application launcher using gtk-launch."""

import logging
import os
import shutil
import subprocess
import threading

logger = logging.getLogger(__name__)


def _host_env() -> dict[str, str]:
    """Environment for host binaries (strip AppImage LD_LIBRARY_PATH)."""
    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    if "APPDIR" in os.environ:
        env["PATH"] = os.environ.get("PATH_ORIG") or os.environ.get("PATH", "")
    return env


class ApplicationLauncher:
    """Launches applications by desktop file ID."""

    @staticmethod
    def check_dependencies() -> tuple[bool, str]:
        """Check if gtk-launch is available."""
        if shutil.which("gtk-launch") is None:
            return False, "gtk-launch not found. Install gtk3 package."
        return True, ""

    @staticmethod
    def launch(desktop_file_id: str) -> tuple[bool, str]:
        """Launch an application and reap the child process.

        Returns:
            (success, error_message)
        """
        try:
            process = subprocess.Popen(
                ["gtk-launch", desktop_file_id],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                start_new_session=True,
                env=_host_env(),
            )

            try:
                return_code = process.wait(timeout=0.1)
            except subprocess.TimeoutExpired:
                # Still running: reap it in the background to avoid zombies.
                threading.Thread(
                    target=process.communicate, daemon=True
                ).start()
                return True, ""

            if return_code != 0:
                stderr = ""
                if process.stderr is not None:
                    stderr = process.stderr.read().decode(errors="replace").strip()
                    process.stderr.close()
                error = f"Launch failed: {stderr}"
                logger.error("Failed to launch %s: %s", desktop_file_id, error)
                return False, error

            if process.stderr is not None:
                process.stderr.close()
            return True, ""

        except FileNotFoundError:
            error = "gtk-launch not found"
            logger.error("Failed to launch %s: %s", desktop_file_id, error)
            return False, error
        except Exception as e:
            error = f"Unexpected error: {e}"
            logger.exception("Failed to launch %s", desktop_file_id)
            return False, error
