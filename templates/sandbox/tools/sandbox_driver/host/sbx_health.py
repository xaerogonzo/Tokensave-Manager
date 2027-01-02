"""Reading the application's log and deciding whether it is still healthy, as pure functions.

The log is a `RotatingFileHandler` file (2 MB, five backups), so a byte offset into `app.log` is
wrong as soon as it rotates. `LogCursor` follows CONTENT: each file is identified by a fingerprint of
its first bytes, which survives a rename from `app.log` to `app.log.1`.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

#: `2026-12-31 10:00:00 ERROR    pkg.ui [MainThread] message` (the format the app's own logger writes; change this
#: pattern when a project logs differently, and the fixture test will say what it no longer reads)
_RECORD = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (\w+)\s+(\S+) \[([^\]]*)\] (.*)$")

#: An error the sandbox's own configuration (no network, none of the project's external tools) makes EXPECTED. The raw
#: record is kept either way; this only decides which section of the report it lands in.
OFFLINE_MARKERS = ("getaddrinfo", "Name or service not known", "Max retries exceeded", "URLError",
                   "ConnectionError", "Network is unreachable", "No connection could be made")
MISSING_TOOL_MARKERS = ("not set up", "executable_path", "is not installed", "not found on PATH")


@dataclass(frozen=True)
class LogRecord:
    timestamp: str
    level: str
    logger: str
    thread: str
    message: str  # first line plus any continuation lines (a traceback)
    raw: str

    @property
    def is_error(self) -> bool:
        return self.level in ("ERROR", "CRITICAL")


def parse_records(text: str) -> list[LogRecord]:
    """Group lines into records; a line that does not start a record continues the previous one."""
    records: list[dict] = []
    for line in text.splitlines():
        m = _RECORD.match(line)
        if m:
            records.append({"ts": m[1], "level": m[2], "logger": m[3], "thread": m[4], "msg": [m[5]], "raw": [line]})
        elif records:
            records[-1]["msg"].append(line)
            records[-1]["raw"].append(line)
    return [LogRecord(r["ts"], r["level"], r["logger"], r["thread"], "\n".join(r["msg"]), "\n".join(r["raw"]))
            for r in records]


def classify_record(rec: LogRecord) -> str:
    """'none' | 'warning' | 'expected_offline' | 'missing_tool' | 'error'. Only 'error' is a bug candidate."""
    if not rec.is_error:
        return "warning" if rec.level == "WARNING" else "none"
    text = rec.message
    if any(m in text for m in OFFLINE_MARKERS):
        return "expected_offline"
    if any(m in text for m in MISSING_TOOL_MARKERS):
        return "missing_tool"
    return "error"


def _fingerprint(path: Path) -> str | None:
    """Identity of a log file: a hash of its FIRST COMPLETE LINE, which never changes as the file grows.

    (Hashing a fixed number of bytes changes while the file is still shorter than that.) None until
    the first line is complete.
    """
    with path.open("rb") as handle:
        head = handle.read(1024)
    first, newline, _ = head.partition(b"\n")
    return hashlib.sha1(first).hexdigest() if newline else None


@dataclass
class LogCursor:
    """Remembers how far into each log file has been read, following files across rotation."""

    folder: Path
    stem: str = "app.log"   # sandbox-project.json: log_stem
    _offsets: dict[str, int] = field(default_factory=dict)  # fingerprint -> bytes consumed

    def _files(self) -> list[Path]:
        names = [p for p in self.folder.glob(self.stem + "*") if p.is_file()]
        return sorted(names, key=lambda p: p.stat().st_mtime)

    def poll(self) -> list[LogRecord]:
        """Records added since the last poll, oldest file first. Never repeats a record."""
        new_text: list[str] = []
        for path in self._files():
            try:
                size = path.stat().st_size
                if size == 0:
                    continue
                key = _fingerprint(path)
                if key is None:
                    continue
                start = self._offsets.get(key, 0)
                if size < start:  # truncated in place: begin again
                    start = 0
                with path.open("rb") as handle:
                    handle.seek(start)
                    chunk = handle.read()
                # only whole lines: a line still being written is left for the next poll
                cut = chunk.rfind(b"\n") + 1
                if cut == 0:
                    continue
                self._offsets[key] = start + cut
                new_text.append(chunk[:cut].decode("utf-8", errors="replace"))
            except OSError:
                continue
        return parse_records("".join(new_text))


def classify_process(*, alive: bool, responsive: bool | None, exit_code: int | None,
                     harness_killed: bool, crash_artifacts: list[str]) -> str:
    """One word for the application's state. A kill by the harness is never called a crash.

    ok               running and answering
    hang             running, but a bounded responsiveness probe timed out
    harness_killed   the driver ended it on purpose (fault injection, cleanup)
    crash            gone AND there is evidence of a crash (an artefact, or a fault-style exit code)
    process_exit     gone with no evidence either way (a normal quit, or one we cannot explain)
    unknown          alive but responsiveness was not measured
    """
    if alive:
        if responsive is None:
            return "unknown"
        return "ok" if responsive else "hang"
    if harness_killed:
        return "harness_killed"
    if crash_artifacts or (exit_code is not None and (exit_code < 0 or exit_code >= 0xC0000000)):
        return "crash"
    return "process_exit"
