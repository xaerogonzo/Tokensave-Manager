"""sandbox_template -- the Windows Sandbox GUI driver kit, scaffolded into NEW projects.

`templates/sandbox/` is a working kit measured in OpenChem Studio (see its
`tools/sandbox_driver/README.md`): it drives a project's FROZEN build inside
Windows Sandbox with real input while the person at the host keeps their mouse.
Manager carries it as measured findings plus a reference, not as a framework.

Same lifecycle as the other templates (`helpers/drive_template`): copied once,
never refreshed, never overwritten. Two differences, both forced by the kit:

* The kit's own tests locate it by relative path (`tools/sandbox_driver/`,
  `tests/`), so it lands at the project root in those paths, not in a staging
  folder. Copying is byte-exact: the scripts are CRLF and hashed by the guest.
* One file is written, not copied: `sandbox-project.json`, the only per-project
  file. Its values are GUESSES from the folder name (`project_config`); the
  README says to check each one.

The in-process driver (`templates/drive/`) and this kit do not talk to each
other. See docs/gotchas/sandboxed-gui-test-no-real-mouse.md.
"""

from __future__ import annotations

import json
import os
import re

SOURCE_DIR = "sandbox"
PROJECT_FILE = "tools/sandbox_driver/sandbox-project.json"

#: The kit, by name, relative to both `templates/sandbox/` and the project root.
#: Fixed like the other templates: no directory walk. `export_kit.py` is left
#: out on purpose (it is how the source project re-exports itself).
KIT = (
    "tools/sandbox_driver/README.md",
    "tools/sandbox_driver/sandbox.ps1",
    "tools/sandbox_driver/agent.ps1",
    "tools/sandbox_driver/input.ps1",
    "tools/sandbox_driver/guest/Start-App.ps1",
    "tools/sandbox_driver/guest/Check-App.ps1",
    "tools/sandbox_driver/guest/Probe-Ui.ps1",
    "tools/sandbox_driver/guest/Probe-Input.ps1",
    "tools/sandbox_driver/guest/InputProbeWindow.ps1",
    "tools/sandbox_driver/host/sbx_protocol.py",
    "tools/sandbox_driver/host/sbx_health.py",
    "tools/sandbox_driver/host/sbx_report.py",
    "tools/sandbox_driver/host/sbx_input.py",
    "tests/test_sandbox_kit.py",
    "tests/fixtures/sandbox_input_matrix.json",
)

#: A worked crawl from the project the kit came from: a pattern to read, not
#: kit. Optional; lands under tools/sandbox_driver/examples/openchem/.
EXAMPLES = (
    "examples/openchem/guest/Crawl-Menus.ps1",
    "examples/openchem/guest/Crawl-Keys.ps1",
    "examples/openchem/guest/Flows.ps1",
    "examples/openchem/host/menu_inventory.py",
    "examples/openchem/host/sbx_judge.py",
    "examples/openchem/host/build_report.py",
    "examples/openchem/sandbox-project.json",
)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower()) or "app"


def project_config(project_root: str, toolkit: str = "tk") -> dict:
    """Guessed `sandbox-project.json` values for a project folder.

    Every value is a guess the person must check: the exe name, the data-root
    variable and the log name are the application's, not the folder's.
    """
    name = os.path.basename(os.path.abspath(project_root)) or "App"
    slug = _slug(name)
    compact = re.sub(r"[^A-Za-z0-9]", "", name) or "App"
    drive = os.path.splitdrive(os.path.abspath(project_root))[0] or "C:"
    work = "%s\\_scratch\\%s-sandbox" % (drive, compact)
    clear = [slug.upper() + "_DRIVE", slug.upper() + "_DRIVE_REPORT"]
    if toolkit == "qt":
        clear += ["QT_QPA_PLATFORM", "QTWEBENGINE_CHROMIUM_FLAGS"]
    return {
        "name": name,
        "slug": slug,
        "exe": compact + ".exe",
        "work": work,
        "app": work + "\\app",
        "data_root_env": slug.upper() + "_DATA_ROOT",
        "clear_env": clear,
        "log_stem": slug + ".log",
        "log_dir": "logs",
        "crash_pattern": re.escape(compact),
        "helper_process": "",
        "window_wait_seconds": 90,
    }


def _copy_bytes(src: str, dest: str, rel: str) -> str:
    """Byte-exact, atomic, never overwriting. One line saying what happened."""
    try:
        with open(src, "rb") as handle:
            data = handle.read()
    except OSError:
        return "%s: template file could not be read - skipped" % rel
    if not data:
        return "%s: template file is empty - skipped" % rel
    if os.path.lexists(dest):
        return "%s already exists - left alone" % rel
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".part"
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, dest)
    except OSError as exc:
        return "%s: could not write - %s" % (rel, exc)
    return "Created %s" % rel


def scaffold_sandbox_template(template_dir: str, project_root: str,
                              toolkit: str = "tk",
                              examples: bool = False) -> "list[str]":
    """Copy the kit into the project and write its `sandbox-project.json`.

    Returns one line per file; "Created ..." lines are what changed.
    """
    base = os.path.join(template_dir, SOURCE_DIR)
    lines = []
    for rel in KIT:
        lines.append(_copy_bytes(os.path.join(base, rel),
                                 os.path.join(project_root, rel), rel))
    if examples:
        for rel in EXAMPLES:
            target = "tools/sandbox_driver/" + rel
            lines.append(_copy_bytes(os.path.join(base, rel),
                                     os.path.join(project_root, target), target))
    dest = os.path.join(project_root, PROJECT_FILE)
    if os.path.lexists(dest):
        lines.append("%s already exists - left alone" % PROJECT_FILE)
    else:
        text = json.dumps(project_config(project_root, toolkit), indent=2) + "\n"
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest + ".part", "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            os.replace(dest + ".part", dest)
            lines.append("Created %s (values are guesses: check them)" % PROJECT_FILE)
        except OSError as exc:
            lines.append("%s: could not write - %s" % (PROJECT_FILE, exc))
    return lines


def wrote_anything(lines) -> bool:
    return any(line.startswith("Created ") for line in lines)
