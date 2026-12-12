"""Run a drive script against a throwaway data folder, without taking focus.

    python run_isolated.py --prefix MYAPP check.json -- python app.py

Sets `<PREFIX>_DRIVE`, `<PREFIX>_DRIVE_REPORT` (beside the script) and
`<PREFIX>_DATA_ROOT` (a scratch folder, removed afterwards), then judges the
report. Isolation holds only if the app reads `<PREFIX>_DATA_ROOT` (see
`debug_drive_tk.data_root`) and if it has no single-instance lock, or skips it
when driven. A step that writes a real project or file still writes it.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_SW_SHOWNOACTIVATE = 4


def _kill_tree(process: subprocess.Popen) -> None:
    """This process and its children, by pid. Never by image name."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                       capture_output=True, check=False,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        process.kill()


def run(script: Path, command: "list[str]", prefix: str,
        timeout: float = 180.0) -> "tuple[bool, str]":
    """(passed, reason). Anything short of a fresh passing report is a failure."""
    script = script.resolve()
    report = script.with_suffix(".report.json")
    report.unlink(missing_ok=True)          # an old report must not pass a new run
    scratch = tempfile.mkdtemp(prefix=prefix.lower() + "-drive-")
    env = dict(os.environ)
    env.update({prefix + "_DRIVE": str(script),
                prefix + "_DRIVE_REPORT": str(report),
                prefix + "_DATA_ROOT": scratch})
    startup = None
    if sys.platform == "win32":
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = _SW_SHOWNOACTIVATE
    try:
        process = subprocess.Popen(command, env=env, startupinfo=startup)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(process)
            return False, "timed out after %ss" % timeout
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    try:
        verdict = json.loads(report.read_text(encoding="utf-8")).get("verdict")
    except (OSError, ValueError, AttributeError):
        return False, "no readable report (exit %s)" % code
    if code != 0 or verdict != "PASS":
        return False, "verdict %s, exit %s - see %s" % (verdict, code, report)
    return True, "report %s" % report


def main(argv: "list[str] | None" = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--" not in argv:
        print("usage: run_isolated.py --prefix NAME script.json -- command ...")
        return 2
    cut = argv.index("--")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("script", type=Path)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--timeout", type=float, default=180.0)
    args = parser.parse_args(argv[:cut])
    ok, reason = run(args.script, argv[cut + 1:], args.prefix, args.timeout)
    print(("PASS " if ok else "FAIL ") + reason)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
