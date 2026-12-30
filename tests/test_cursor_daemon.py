"""Cursor's agent host daemon store (`~/.grok`): transcripts, titles, folders and
recent activity."""

import json
import os
import time

import pytest

from helpers import cursor_daemon as cd
from helpers import cursor_tasks, cursor_transcript
from helpers.session_context import find_cursor_transcript


@pytest.fixture
def daemon(fake_home):
    return os.path.join(fake_home, ".grok", "agent-host-daemon")


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _chat(daemon, sid, cwd, title="Named chat", updated=None, **extra):
    record = {"role": "user", "message": {"content": [
        {"type": "text", "text": "<user_query>\nfirst prompt\n</user_query>"}]}}
    _write(os.path.join(daemon, "projects", "w", "agent-transcripts", sid, sid + ".jsonl"),
           json.dumps(record) + "\n")
    meta = {"schemaVersion": 1, "title": title, "workspacePaths": [cwd],
            "updatedAtMs": int((updated or time.time()) * 1000), **extra}
    _write(os.path.join(daemon, "sessions", sid, "meta.json"), json.dumps(meta))


def _beat(daemon, age=0, turns=1):
    _write(os.path.join(daemon, "lifecycle", "heartbeat.json"), json.dumps(
        {"wallMs": int((time.time() - age) * 1000), "activeTurns": turns}))


def test_daemon_chat_is_listed_with_cursors_title_and_folder(daemon, tmp_path):
    project = tmp_path / "Repo"
    project.mkdir()
    _chat(daemon, "abc", str(project))

    [row] = cursor_tasks.scan_cursor_sessions([str(project)])

    assert (row["title"], row["project_display"]) == ("Named chat", "Repo")
    assert row["cwd"] == str(project) == row["project_path"]
    assert row["resolution"] == cursor_tasks.RES_MATCHED
    assert find_cursor_transcript("abc") == row["path"]


def test_old_and_new_folders_are_both_read_newest_copy_wins(daemon, fake_home, tmp_path):
    _chat(daemon, "new", str(tmp_path))
    for sid in ("old", "new"):
        path = os.path.join(fake_home, ".cursor", "projects", "w",
                            "agent-transcripts", sid, sid + ".jsonl")
        _write(path, "{}\n")
        os.utime(path, (1, 1))

    found = {t.session_id: t.path for t in cursor_transcript.list_transcripts()}

    assert set(found) == {"old", "new"}
    assert ".grok" in found["new"]


def test_recent_chats_leaves_out_old_archived_and_unknown(daemon, tmp_path):
    _beat(daemon)
    _chat(daemon, "live", str(tmp_path))
    _chat(daemon, "stale", str(tmp_path), updated=time.time() - 3600)
    _chat(daemon, "gone", str(tmp_path), isArchived=True)

    recent = cd.recent_chats(["live", "stale", "gone", "nometa"])

    assert [c.session_id for c in recent.chats] == ["live"]
    assert "1 turn working" in recent.note


def test_a_stopped_or_unreadable_host_is_not_an_empty_list(daemon, tmp_path):
    _chat(daemon, "live", str(tmp_path))
    assert "could not check" in cd.recent_chats(["live"]).note
    _beat(daemon, age=3600)
    assert "not running" in cd.recent_chats(["live"]).note


def test_no_daemon_says_nothing(fake_home):
    assert cd.recent_chats(["x"]) == cd.Recent("")


def test_newer_schema_is_not_read(daemon, tmp_path):
    _chat(daemon, "abc", str(tmp_path), schemaVersion=2)
    assert cd.session_meta("abc") is None
