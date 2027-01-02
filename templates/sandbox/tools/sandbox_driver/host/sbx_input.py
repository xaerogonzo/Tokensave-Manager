"""Judges the input-fidelity matrix that guest/Probe-Input.ps1 produces: for each input mode, what a plain window
RECEIVED for each action the driver offers, against what that mode is documented to deliver.

Pure: it reads a result and says which rows held. It decides nothing about the application under test; it tells
the person writing a flow which pointer actions they can rely on in which mode, and notices when Windows Sandbox,
Windows or the driver changes that.

A row's `received` is a string of tokens, one per distinct event: the event kind, then its button, wheel delta and
held modifiers when it has them (``down.Left.Control``), ``xN`` when it repeated.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Action name -> tokens that must appear (regular expressions, each searched in the received string).
_ALL_CLICKS = {
    "left click": [r"\bdown\.Left\b", r"\bup\.Left\b"],
    "double click": [r"\bdoubleclick"],
    "button click": [r"\bbutton-click"],
    "click the menu item": [r"\bmenu-item-click"],
}

# What each mode must deliver. A mode that cannot do an action must REFUSE it with a "not possible" message:
# doing something else quietly is how a hover test passes without hovering.
REQUIRED: dict[str, dict[str, list[str]]] = {
    "post": {
        **_ALL_CLICKS,
        "move": [r"\bmove"],
        "hover 1.5 s": [r"\bmove"],
        "middle click": [r"\bdown\.Middle\b", r"\bup\.Middle\b"],
        "ctrl+click": [r"\bdown\.Left\.Control\b"],
        "shift+click": [r"\bdown\.Left\.Shift\b"],
        "wheel up": [r"\bwheel\.120\b"],
        "wheel down x3": [r"\bwheel\.-120x3\b"],
        "ctrl+wheel": [r"\bwheel\.120\.Control\b"],
        "h-wheel": [r"\bhwheel\.120\b"],
        "drag in panel": [r"\bdown\.Left\b", r"\bup\.Left\b", r"\bmove"],
        "right drag": [r"\bdown\.Right\b", r"\bcontext-menu\b"],
        "right click (menu opens)": [r"\bcontext-menu\b"],
    },
    "touch": {
        **_ALL_CLICKS,
        "ctrl+click": [r"\bkey\b", r"\bdown\b"],   # the press arrives as a touch-synthesised mouse press
        "shift+click": [r"\bkey\b", r"\bdown\b"],
        "drag in panel": [r"\bdown\b", r"\bup\b", r"\bmove"],
        "drag and drop (OLE)": [r"\bdragenter|drag-enter\b", r"\bdropped\b"],
        "right click (menu opens)": [r"\bcontext-menu\b"],
    },
}

# Refusals a mode MUST give, so a caller learns it cannot do this there.
MUST_REFUSE: dict[str, set[str]] = {
    "post": set(),
    "touch": {"move", "hover 1.5 s", "middle click", "wheel up", "wheel down x3", "ctrl+wheel", "h-wheel", "right drag"},
}

# Known limits: the mode does not deliver it. If it ever does, that is news and is reported as such.
KNOWN_LIMITS: dict[str, dict[str, str]] = {
    "post": {"drag and drop (OLE)": r"\bdropped\b"},
    "touch": {},
}


@dataclass(frozen=True)
class RowVerdict:
    action: str
    verdict: str  # held | broken | refused-as-expected | limit-confirmed | limit-lifted
    detail: str = ""


def judge(mode: str, rows: list[dict]) -> list[RowVerdict]:
    """One verdict per row. 'broken' is a regression in the mode's documented behaviour."""
    required = REQUIRED.get(mode)
    if required is None:
        return [RowVerdict(r.get("action", "?"), "broken", f"no expectations written for mode {mode!r}") for r in rows]
    out: list[RowVerdict] = []
    for row in rows:
        action, refused, received = row.get("action", ""), row.get("refused") or "", row.get("received") or ""
        if action in MUST_REFUSE.get(mode, set()):
            ok = "not possible" in refused or "only a left drag" in refused
            out.append(RowVerdict(action, "refused-as-expected" if ok else "broken", "" if ok else f"should refuse; received {received!r}"))
            continue
        if refused:
            out.append(RowVerdict(action, "broken", f"refused: {refused}"))
            continue
        if action in KNOWN_LIMITS.get(mode, {}):
            lifted = re.search(KNOWN_LIMITS[mode][action], received) is not None
            out.append(RowVerdict(action, "limit-lifted" if lifted else "limit-confirmed", received))
            continue
        missing = [pattern for pattern in required.get(action, []) if not re.search(pattern, received)]
        if action not in required:
            out.append(RowVerdict(action, "broken", "no expectation written for this action"))
        elif missing:
            out.append(RowVerdict(action, "broken", f"missing {missing}; received {received!r}"))
        else:
            out.append(RowVerdict(action, "held"))
    return out


def summary(verdicts: list[RowVerdict]) -> str:
    broken = [v for v in verdicts if v.verdict == "broken"]
    lifted = [v for v in verdicts if v.verdict == "limit-lifted"]
    head = f"{len(verdicts) - len(broken)} of {len(verdicts)} rows as documented"
    if broken:
        head += "; BROKEN: " + "; ".join(f"{v.action} ({v.detail})" for v in broken)
    if lifted:
        head += "; a documented limit no longer applies: " + ", ".join(v.action for v in lifted)
    return head
