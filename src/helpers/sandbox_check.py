"""sandbox_check -- is Windows Sandbox usable on this machine? (Doctor, warn-only)

BLOCKED is not an app failure: a machine without the feature simply cannot run
the sandboxed GUI driver, and nothing in the project is wrong. So this reports a
state and a reason, never a violation, and is silent for a project that did not
scaffold the kit.

What is checked, and what is not. `wsb` (the CLI that starts, execs and stops a
sandbox) and `System32\\WindowsSandbox.exe` (present once the feature is on) are
file facts anyone can read. The feature's enabled state itself needs admin to
query, so it is NOT asked: the first `sandbox.ps1 start` is the real test. On
the machine this was written on, `wsb` was an execution alias under WindowsApps
and there was no `System32\\wsb.exe`, so the CLI is looked up on PATH rather than
at a fixed path. `wsb` needs Windows 11 24H2 (build 26100).
"""

from __future__ import annotations

import os
import shutil
import sys

KIT_MARKER = os.path.join("tools", "sandbox_driver", "sandbox.ps1")
MIN_BUILD = 26100  # Windows 11 24H2, the first build with the `wsb` CLI

OK = "OK"
BLOCKED = "BLOCKED"


def uses_sandbox_kit(project_path: str) -> bool:
    return os.path.isfile(os.path.join(project_path, KIT_MARKER))


def check(platform=None, build=None, which=shutil.which, exists=os.path.exists,
          system_root=None) -> "tuple[str, list[str]]":
    """(OK|BLOCKED, reasons). Every probe is injectable, so it is tested without Windows."""
    platform = sys.platform if platform is None else platform
    if platform != "win32":
        return BLOCKED, ["not Windows: Windows Sandbox does not exist here"]
    if build is None:
        build = getattr(sys.getwindowsversion(), "build", 0)
    root = system_root or os.environ.get("SystemRoot", r"C:\Windows")
    reasons = []
    if build < MIN_BUILD:
        reasons.append("Windows build %d is older than %d (11 24H2), which has the wsb CLI"
                       % (build, MIN_BUILD))
    if not exists(os.path.join(root, "System32", "WindowsSandbox.exe")):
        reasons.append("WindowsSandbox.exe is not in System32: the Windows Sandbox "
                       "feature is off or the edition has none (Home has none)")
    if not which("wsb"):
        reasons.append("`wsb` is not on PATH (the CLI the driver starts and stops with)")
    return (BLOCKED, reasons) if reasons else (OK, [])


def audit_windows_sandbox(project_path: str, **probes) -> "list[str]":
    """Doctor lines for one project; [] when it has no kit or the sandbox is usable."""
    if not uses_sandbox_kit(project_path):
        return []
    state, reasons = check(**probes)
    if state == OK:
        return []
    return (["  Windows Sandbox: BLOCKED (not an application failure; the sandboxed GUI "
             "tests cannot run on this machine)"]
            + ["  - " + r for r in reasons]
            + ["  The feature's enabled state needs admin to read, so it is not asked; "
               "`tools/sandbox_driver/sandbox.ps1 preflight` repeats the wsb check and "
               "the first `start` is the real test. Only one sandbox can run at a time."])
