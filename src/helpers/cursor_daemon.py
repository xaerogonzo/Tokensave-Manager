"""Cursor's agent host daemon, which keeps desktop chats under ``~/.grok``.

Measured 2026-12-29 (Cursor 3.36.4): the desktop app moved its agent into a
daemon that writes here instead of ``~/.cursor``::

    ~/.grok/agent-host-daemon/projects/<workspace>/agent-transcripts/...
    ~/.grok/agent-host-daemon/sessions/<chat-id>/meta.json   title, workspacePaths,
                                                             updatedAtMs, isArchived
    ~/.grok/agent-host-daemon/sessions/<chat-id>/session.sqlite(-wal)
    ~/.grok/agent-host-daemon/lifecycle/heartbeat.json       pid, wallMs

The transcripts have the old shape, so `cursor_transcript` reads both places.
None of this is documented by Cursor, so a record must earn its way in and
unknown is reported as unknown.

**There is no per-chat "running" signal.** One daemon serves every chat, so the
most that can be said about a chat is when it was last written. `recent_chats`
says exactly that. Only ``meta.json`` and file times are read; the SQLite files
a running daemon holds are never opened.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import NamedTuple

#: Highest `meta.json` schemaVersion this code was written against.
MAX_SCHEMA_VERSION = 1

#: A chat written within this long is listed as recent.
RECENT_WINDOW_SECONDS = 30 * 60

#: The daemon's own heartbeat budget is 60 s; three missed is not running.
HEARTBEAT_STALE_SECONDS = 180

_SESSION_ID = re.compile(r"[A-Za-z0-9_\-]+")


def daemon_dir() -> str:
    """``~/.grok/agent-host-daemon``, resolved at call time (tests redirect home)."""
    return os.path.join(os.path.expanduser("~"), ".grok", "agent-host-daemon")


def _read_json(path: str) -> "dict | None":
    try:
        with open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _seconds(ms) -> float:
    ok = isinstance(ms, (int, float)) and not isinstance(ms, bool) and ms > 0
    return float(ms) / 1000.0 if ok else 0.0


def session_meta(session_id: str) -> "dict | None":
    """``{"title", "cwd", "updated", "archived"}`` for one chat, or None.

    `cwd` is the folder Cursor recorded, so it needs no guessing from the
    transcript's lossy workspace name.
    """
    if not isinstance(session_id, str) or not _SESSION_ID.fullmatch(session_id):
        return None
    data = _read_json(os.path.join(daemon_dir(), "sessions", session_id, "meta.json"))
    if data is None:
        return None
    version = data.get("schemaVersion", 0)
    if not isinstance(version, int) or version > MAX_SCHEMA_VERSION:
        return None
    paths = data.get("workspacePaths")
    first = paths[0] if isinstance(paths, list) and paths else ""
    title = data.get("title")
    return {
        "title": title.strip() if isinstance(title, str) else "",
        "cwd": os.path.normpath(first) if isinstance(first, str) and os.path.isabs(first) else "",
        "updated": _seconds(data.get("updatedAtMs")),
        "archived": data.get("isArchived") is True,
    }


def _last_written(session_id: str, meta: dict) -> float:
    """Newer of the recorded update time and a NON-EMPTY write-ahead log: an
    empty one is touched just by opening the chat."""
    wal = os.path.join(daemon_dir(), "sessions", session_id, "session.sqlite-wal")
    try:
        stat = os.stat(wal)
    except OSError:
        return meta["updated"]
    return max(meta["updated"], stat.st_mtime) if stat.st_size else meta["updated"]


class Chat(NamedTuple):
    session_id: str
    title: str
    cwd: str
    last_written: float


class Recent(NamedTuple):
    #: "" when there is nothing to report (no daemon on this machine).
    note: str
    chats: tuple = ()


def recent_chats(session_ids, now: "float | None" = None) -> Recent:
    """The chats among *session_ids* written in the last half hour.

    Pass the ids of top-level transcripts: subagent chats have a `meta.json` too
    and are not the person's sessions.
    """
    now = time.time() if now is None else now
    if not os.path.isdir(daemon_dir()):
        return Recent("")
    beat = _read_json(os.path.join(daemon_dir(), "lifecycle", "heartbeat.json"))
    wall = _seconds(beat.get("wallMs")) if beat else 0.0
    if not wall:
        return Recent("Cursor: could not check whether its agent host is running.")
    if now - wall > HEARTBEAT_STALE_SECONDS:
        return Recent("Cursor's agent host is not running.")
    found = []
    for session_id in session_ids:
        meta = session_meta(session_id)
        if meta is None or meta["archived"]:
            continue
        written = _last_written(session_id, meta)
        if now - written <= RECENT_WINDOW_SECONDS:
            found.append(Chat(session_id, meta["title"], meta["cwd"], written))
    found.sort(key=lambda c: c.last_written, reverse=True)
    turns = beat.get("activeTurns")
    working = (" %d turn%s working now." % (turns, "" if turns == 1 else "s")
               if isinstance(turns, int) else "")
    return Recent(
        "Cursor chats written in the last %d minutes: %d.%s Cursor does not say which "
        "chat is running, so this is recent activity." %
        (RECENT_WINDOW_SECONDS // 60, len(found), working), tuple(found))
