"""Host environment and detached process spawning."""

import logging
import os
import subprocess
import threading
from collections.abc import Mapping

logger = logging.getLogger(__name__)


_APPIMAGE_VARS = {"LD_LIBRARY_PATH", "ARGV0", "APPIMAGE", "APPDIR", "OWD"}


def host_env(environ: Mapping[str, str] = os.environ) -> dict[str, str]:
    """Environment for host binaries (strip AppImage LD_LIBRARY_PATH)."""
    env = {k: v for k, v in environ.items() if k not in _APPIMAGE_VARS}
    if "APPDIR" in environ:
        env["PATH"] = environ.get("PATH_ORIG") or environ.get("PATH", "")
    return env


def spawn_detached(cmd: list[str]) -> bool:
    """Start cmd detached with the host env and reap it on a daemon thread."""
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=host_env(),
        )
    except Exception as exc:
        logger.warning("Failed to start %s: %s", cmd, exc)
        return False
    threading.Thread(target=process.wait, daemon=True).start()
    return True
