"""A file log that survives the process, and cannot be filled by one failure.

Call `configure_logging()` once at startup, then use `logging.getLogger(__name__)`.
An unwritable data folder degrades to console-only: logging must never be the
reason the application fails to start.
"""

from __future__ import annotations

import logging
import logging.handlers
import re
import sys
import threading
import traceback

import app_paths

_UUID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_NUMBER = re.compile(r"\d+")
_FORMAT = "%(asctime)s %(levelname)s %(name)s [%(threadName)s] %(message)s"


def failure_key(record: logging.LogRecord) -> tuple:
    """Two records are one failure when they happened in the same place: level,
    logger, exception type, innermost frame, and the message with its ids and
    numbers removed."""
    kind, frame = "", "%s:%s" % (record.pathname, record.lineno)
    if record.exc_info and record.exc_info[0] is not None:
        kind = record.exc_info[0].__name__
        frames = traceback.extract_tb(record.exc_info[2])
        if frames:
            frame = "%s:%s" % (frames[-1].filename, frames[-1].lineno)
    text = _NUMBER.sub("#", _UUID.sub("<id>", record.getMessage()))
    return record.levelno, record.name, kind, frame, text


class CollapseRepeats(logging.Filter):
    """Let a warning or error through `keep` times, then drop it, saying so once."""

    def __init__(self, keep: int = 3) -> None:
        super().__init__()
        self._keep, self._seen = keep, {}
        self._lock = threading.Lock()

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno < logging.WARNING:
            return True
        key = failure_key(record)
        with self._lock:
            count = self._seen[key] = self._seen.get(key, 0) + 1
        if count == self._keep:
            record.msg = "%s (further repeats of this are not logged)" % record.getMessage()
            record.args = None
        return count <= self._keep


def configure_logging(level: int = logging.INFO) -> "str | None":
    """Attach the handlers. Returns the log file's path, or None without one."""
    root = logging.getLogger()
    root.setLevel(level)
    handlers: "list[logging.Handler]" = []
    path = None
    try:
        path = app_paths.subdirectory("logs") / "app.log"
        handlers.append(logging.handlers.RotatingFileHandler(
            path, maxBytes=2_000_000, backupCount=3, encoding="utf-8"))
    except OSError:
        path = None
    if sys.stderr is not None:          # a windowed build has no console
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(logging.Formatter(_FORMAT))
        handler.addFilter(CollapseRepeats())
        root.addHandler(handler)

    previous = sys.excepthook

    def record_uncaught(kind, value, tb):
        logging.getLogger("uncaught").critical(
            "uncaught exception", exc_info=(kind, value, tb))
        previous(kind, value, tb)

    sys.excepthook = record_uncaught
    return str(path) if path else None
