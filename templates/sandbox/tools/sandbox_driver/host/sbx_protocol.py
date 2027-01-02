"""The host/guest file protocol of the sandbox driver, as pure functions.

The host writes numbered scripts into a share the guest reads; the guest writes a JSON result
beside a `.done` marker into a folder the host reads. Both ends are files, so every way a file can be
wrong (half written, left over from an earlier run, for another step, altered) must be refused
rather than accepted as "the answer". Nothing here touches the sandbox.

    script  N.ps1   first line  `# SBX {"run":..., "seq":N, "sha256":<of the body>, "timeout":s, "desc":...}`
    result  N.json  {"run", "seq", "sha256" (of the script body it ran), "status", "output", ...}
            N.done  written LAST; the host looks at the result only once it exists
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

HEADER = "# SBX "

#: What the guest may say happened to one script. Anything else is refused as malformed.
RESULT_STATUSES = frozenset({"ok", "error", "timeout"})


def body_hash(body: str) -> str:
    return hashlib.sha256(body.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def make_script(run_id: str, seq: int, body: str, *, timeout: int = 120, desc: str = "") -> str:
    """The text written to `N.ps1`: one header line naming the run and step, then the code."""
    header = {"run": run_id, "seq": seq, "sha256": body_hash(body), "timeout": timeout, "desc": desc}
    return f"{HEADER}{json.dumps(header, sort_keys=True)}\n{body}"


@dataclass(frozen=True)
class Script:
    run: str
    seq: int
    sha256: str
    timeout: int
    desc: str
    body: str


def parse_script(text: str) -> Script:
    """Read a script back (the guest does this); raises `ValueError` on anything it should not run."""
    text = text.lstrip("\ufeff")
    first, _, body = text.partition("\n")
    if not first.startswith(HEADER):
        raise ValueError("no SBX header")
    try:
        header = json.loads(first[len(HEADER):])
    except json.JSONDecodeError as exc:
        raise ValueError(f"unreadable SBX header: {exc}") from exc
    for key in ("run", "seq", "sha256", "timeout"):
        if key not in header:
            raise ValueError(f"SBX header lacks {key!r}")
    if header["sha256"] != body_hash(body):
        raise ValueError("script body does not match its hash (altered or half written)")
    return Script(str(header["run"]), int(header["seq"]), header["sha256"], int(header["timeout"]),
                  str(header.get("desc", "")), body)


def accept_result(run_id: str, seq: int, sent_body: str, raw: str) -> tuple[dict | None, str]:
    """(result, "") when `raw` is the answer to script `seq` of this run; (None, reason) otherwise."""
    try:
        result = json.loads(raw.lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        return None, f"malformed result JSON: {exc}"
    if not isinstance(result, dict):
        return None, "result is not an object"
    if result.get("run") != run_id:
        return None, f"result belongs to run {result.get('run')!r}, not {run_id!r}"
    if result.get("seq") != seq:
        return None, f"result is for step {result.get('seq')!r}, not {seq}"
    if result.get("sha256") != body_hash(sent_body):
        return None, "result answers a different script body"
    if result.get("status") not in RESULT_STATUSES:
        return None, f"unknown result status {result.get('status')!r}"
    return result, ""


def is_started(seen_markers: set[str], seq: int) -> str:
    """Tell 'never picked up' from 'picked up and stuck', given the markers the guest has written.

    The guest writes `N.start` before running a script and `N.done` after. Used only to word a timeout.
    """
    if f"{seq}.done" in seen_markers:
        return "finished"
    if f"{seq}.start" in seen_markers:
        return "started-and-hung"
    return "never-started"
