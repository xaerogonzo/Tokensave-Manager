"""Where this application keeps its data, and how to move it.

Order: `<ENV_PREFIX>_DATA_ROOT` (tests, driven runs, portable installs), then the
folder named in `data_root.txt` inside the default folder, then the default:
`%LOCALAPPDATA%\\<APP_NAME>` on Windows, `$XDG_DATA_HOME/<APP_NAME>` elsewhere.

Ask this module at the moment of use; a path cached at import ignores the
override. It imports nothing from the application, so any layer may use it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "MyApp"
ENV_PREFIX = "MYAPP"
_POINTER = "data_root.txt"


def default_data_root() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


def data_root() -> Path:
    override = os.environ.get(ENV_PREFIX + "_DATA_ROOT")
    if override:
        return Path(override)
    try:
        chosen = (default_data_root() / _POINTER).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        chosen = ""
    return Path(chosen) if chosen else default_data_root()


def set_data_root(path: "Path | None") -> None:
    """Remember a location the person chose; None goes back to the default.

    Writes the pointer only. Moving existing data is the caller's decision.
    """
    pointer = default_data_root() / _POINTER
    if path is None:
        pointer.unlink(missing_ok=True)
        return
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(str(Path(path).resolve()), encoding="utf-8")


def subdirectory(name: str) -> Path:
    """A folder under the data root, created on demand."""
    folder = data_root() / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder
