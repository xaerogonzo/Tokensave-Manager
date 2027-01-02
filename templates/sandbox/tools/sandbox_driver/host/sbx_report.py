"""Turn a run's step events into a report, and refuse to invent a verdict the evidence does not carry.

Events are one JSON object per line (`events.jsonl`, written by the guest and the host). The report is
generated from them and from nothing else; a later step never changes an earlier step's status.

Statuses
    PASS              the expected postcondition was observed (`postcondition_met` is True)
    FAIL              the application contradicted an explicit expectation
    DRIVER_ERROR      the step could not be performed as written (target missing, ambiguous, disabled)
    EXPECTED_DISABLED the target was disabled in the documented state
    EXPECTED_OFFLINE  an external operation failed the way no-network makes it fail
    BLOCKED           an environment prerequisite is missing (no sandbox feature, no build)
    UNJUDGED          not enough evidence for a verdict
    PROCESS_EXIT / HANG / CRASH   from `sbx_health.classify_process`
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

STATUSES = ("PASS", "FAIL", "DRIVER_ERROR", "EXPECTED_DISABLED", "EXPECTED_OFFLINE", "BLOCKED",
            "UNJUDGED", "PROCESS_EXIT", "HANG", "CRASH")
BUG_STATUSES = ("FAIL", "CRASH", "HANG", "PROCESS_EXIT")


def final_status(event: dict) -> str:
    """The event's status as the report will show it.

    A PASS needs `postcondition_met is True`; a PASS claimed without that is shown UNJUDGED, so a step
    that checked nothing can never read as success. An unknown status is UNJUDGED too.
    """
    status = str(event.get("status", "")).upper()
    if status not in STATUSES:
        return "UNJUDGED"
    if status == "PASS" and event.get("postcondition_met") is not True:
        return "UNJUDGED"
    return status


def unexpected_errors(event: dict) -> list[dict]:
    """Log records on the event that classify as a real error (not offline, not a missing tool)."""
    return [r for r in event.get("log_records", []) if r.get("class") == "error"]


def read_events(path: Path) -> list[dict]:
    events = []
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):  # utf-8-sig: Windows PowerShell 5.1 writes a BOM
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            events.append({"step": f"line {n}", "status": "UNJUDGED", "observed": f"unreadable event: {line[:80]}"})
    return events


def _shot(event: dict) -> str:
    return f"`{event['screenshot']}`" if event.get("screenshot") else "(none)"


def _block(event: dict, status: str) -> list[str]:
    lines = [f"#### {event.get('step', '?')}: {event.get('title') or event.get('command_id') or event.get('action', '')}",
             f"- Status: **{status}**"]
    for key, label in (("command_id", "Command"), ("action", "Action"), ("expected", "Expected"), ("observed", "Observed")):
        if event.get(key):
            lines.append(f"- {label}: {event[key]}")
    lines.append(f"- Screenshot: {_shot(event)}")
    for rec in event.get("log_records", [])[:5]:
        first = str(rec.get("raw", "")).splitlines()[0] if rec.get("raw") else ""
        lines.append(f"- Log ({rec.get('class', '?')}): `{first[:200]}`")
    if event.get("process_state"):
        lines.append(f"- Process: {event['process_state']}")
    return lines + [""]


def render(events: list[dict], identity: dict) -> str:
    """REPORT.md text. `identity` carries run id, commit, exe hash, version, screen, DPI, GPU flags."""
    statuses = [(e, final_status(e)) for e in events]
    # a step during which the application logged an unexpected error is a bug candidate, whatever else it was
    adjusted = []
    for e, s in statuses:
        if s not in BUG_STATUSES and unexpected_errors(e):
            e["observed"] = (e.get("observed", "") + " | an unexpected error was logged during this step").lstrip(" |")
            s = "FAIL"
        adjusted.append((e, s))
    counts = Counter(s for _, s in adjusted)

    out = ["# Sandbox GUI run report", "", "## Build and environment", ""]
    for key in ("run", "commit", "version", "exe_sha256", "screen", "dpi", "gpu_flags", "sandbox_config", "started"):
        out.append(f"- {key}: {identity.get(key, 'not recorded')}")
    out += ["", "## Summary", "", "| Status | Count |", "|---|---|"]
    out += [f"| {s} | {counts[s]} |" for s in STATUSES if counts[s]]
    out.append(f"| total | {len(adjusted)} |")

    sections = (
        ("Bugs", lambda e, s: s in BUG_STATUSES),
        ("Usability notes", lambda e, s: s not in BUG_STATUSES and e.get("kind") == "usability"),
        ("Driver problems", lambda e, s: s == "DRIVER_ERROR"),
        ("Blocked", lambda e, s: s == "BLOCKED"),
        ("Unjudged", lambda e, s: s == "UNJUDGED" and e.get("kind") != "usability"),
        ("Expected (disabled / offline)", lambda e, s: s in ("EXPECTED_DISABLED", "EXPECTED_OFFLINE")),
    )
    shown: set[int] = set()
    for title, pick in sections:
        chosen = [(i, e, s) for i, (e, s) in enumerate(adjusted) if i not in shown and pick(e, s)]
        out += ["", f"## {title} ({len(chosen)})", ""]
        if not chosen:
            out.append("None.")
        for i, e, s in chosen:
            shown.add(i)
            out += _block(e, s)
    passed = counts["PASS"]
    out += ["", f"## Passed ({passed})", "", "Steps listed here had their postcondition observed; their events are in `events.jsonl`.", ""]
    out += [f"- {e.get('step', '?')}: {e.get('title') or e.get('command_id', '')} -- {e.get('observed', '')}"
            for (e, s) in adjusted if s == "PASS"]
    return "\n".join(out)
