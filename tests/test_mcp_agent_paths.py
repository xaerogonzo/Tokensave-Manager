"""Canonical tokensave agent config paths after tokensave 7.19.1.

Antigravity moved from ~/.gemini/antigravity/mcp_config.json to
~/.gemini/config/mcp_config.json (old file still consulted). Kilo now
also reads kilo.json beside kilo.jsonc. These tests hit the path
helpers, not a stubbed candidate list, so a table that forgot the new
file looks unwired on a machine that only has that file.
"""
from __future__ import annotations

import os
from pathlib import Path

from helpers.mcp_agents import (
    _tokensave_agent_destination_path,
    _tokensave_agent_path_candidates,
    _tokensave_agent_wired,
)


def test_antigravity_canonical_is_gemini_config(fake_home):
    home = os.path.expanduser("~")
    expected = os.path.join(home, ".gemini", "config", "mcp_config.json")
    assert _tokensave_agent_destination_path("antigravity") == expected


def test_antigravity_still_detects_legacy_config(fake_home):
    home = Path(os.path.expanduser("~"))
    legacy = home / ".gemini" / "antigravity" / "mcp_config.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text('{"tokensave": {}}', encoding="utf-8")
    candidates = _tokensave_agent_path_candidates("antigravity")
    assert str(legacy) in candidates
    assert _tokensave_agent_wired("antigravity") is True
    assert _tokensave_agent_destination_path("antigravity") == str(legacy)


def test_kilo_candidates_include_json_and_jsonc(fake_home):
    home = os.path.expanduser("~")
    kilo = os.path.join(home, ".config", "kilo")
    assert os.path.join(kilo, "kilo.jsonc") in _tokensave_agent_path_candidates("kilo")
    assert os.path.join(kilo, "kilo.json") in _tokensave_agent_path_candidates("kilo")


def test_kilo_wired_via_json_without_jsonc(fake_home):
    kilo_dir = Path(os.path.expanduser("~")) / ".config" / "kilo"
    kilo_dir.mkdir(parents=True)
    (kilo_dir / "kilo.json").write_text('{"tokensave": {}}', encoding="utf-8")
    assert _tokensave_agent_wired("kilo") is True
    assert not (kilo_dir / "kilo.jsonc").exists()
