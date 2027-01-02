"""Turn the facts the guest observed about one crawled menu command into a status.

The guest only reports facts (did the click land, did a window appear, is the process alive). The verdict is
made here, in a pure function that fails closed: nothing is a PASS unless a postcondition was actually observed.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _sibling(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


#: What each command is EXPECTED to do. Anything not listed is 'activate': click it and watch.
#: A command in `POLICY` with a class other than 'activate' is handled specially by the guest crawler.
#:   exit     ends the application: run last, and the process ending is the expected outcome
#:   toggle   a checkable entry: clicked twice so the setting is left as found
POLICY: dict[str, str] = {
    "exit": "exit",
    "quit": "exit",
}


def policy_for(command_id: str | None, checkable: bool) -> str:
    if command_id in POLICY:
        return POLICY[command_id]
    return "toggle" if checkable else "activate"


def judge(facts: dict) -> dict:
    """`facts` keys: nav, enabled, activated, policy, new_windows (list of names), stuck_windows (list),
    health ({alive, responsive, exit_code, crash_artifacts}), has_reason (tooltip/status tip present),
    harness_killed. Returns {status, observed, kind?, postcondition_met?}."""
    health_mod = _sibling("sbx_health")
    health = facts.get("health") or {}
    state = health_mod.classify_process(
        alive=bool(health.get("alive")), responsive=health.get("responsive"), exit_code=health.get("exit_code"),
        harness_killed=bool(facts.get("harness_killed")), crash_artifacts=list(health.get("crash_artifacts") or []))
    if facts.get("policy") == "exit" and state in ("process_exit", "harness_killed"):
        return {"status": "PASS", "postcondition_met": True, "observed": "the application ended, as an Exit command should"}
    if state == "crash":
        return {"status": "CRASH", "observed": f"the application ended with evidence of a crash (exit {health.get('exit_code')}, {health.get('crash_artifacts')})"}
    if state == "process_exit":
        return {"status": "PROCESS_EXIT", "observed": f"the application ended unexpectedly (exit {health.get('exit_code')})"}
    if state == "hang":
        return {"status": "HANG", "observed": "the main window stopped answering within 3 s"}
    if state == "harness_killed":
        return {"status": "BLOCKED", "observed": "the application was ended by the harness"}

    nav = facts.get("nav")
    if nav in ("not_found", "ambiguous", "not_foreground", "nav_failed"):
        return {"status": "DRIVER_ERROR", "observed": f"could not reach the entry: {nav}"}
    if nav == "disabled" or facts.get("enabled") is False:
        if facts.get("has_reason"):
            return {"status": "EXPECTED_DISABLED", "observed": "disabled, and a reason is shown in its tooltip or status tip"}
        return {"status": "EXPECTED_DISABLED", "kind": "usability",
                "observed": "disabled with no reason exposed (no tooltip or status tip): a person cannot tell why"}
    if not facts.get("activated"):
        return {"status": "UNJUDGED", "observed": "entry found and enabled but not activated"}

    if facts.get("foreign_window") and not facts.get("new_windows"):
        return {"status": "PASS", "postcondition_met": True, "observed": "launched an external program window (closed again by the driver)"}
    windows = list(facts.get("new_windows") or [])
    stuck = list(facts.get("stuck_windows") or [])
    if windows:
        observed = "opened: " + "; ".join(windows)
        out = {"status": "PASS", "postcondition_met": True, "observed": observed}
        if stuck:
            out.update(kind="usability", observed=observed + " | did not close with Escape: " + "; ".join(stuck))
        return out
    return {"status": "UNJUDGED", "observed": "activated; no new window appeared, so the effect is unverified (an effect that is not a window needs its own check)"}
