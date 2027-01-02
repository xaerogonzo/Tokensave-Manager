"""tests/test_sandbox_template.py -- the Windows Sandbox kit scaffolds and then works.

The bar is the task's: the template scaffolds into a scratch project and THAT
project's kit tests pass. None of this starts a sandbox.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from helpers import sandbox_check, sandbox_template as st

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = os.path.join(_ROOT, "templates")
SANDBOX = os.path.join(TEMPLATES, "sandbox")


def _scaffold(tmp_path, name="Fancy Tool", **kw):
    root = tmp_path / name
    root.mkdir()
    return root, st.scaffold_sandbox_template(TEMPLATES, str(root), **kw)


# -- the inventory is the template, exactly --------------------------------

def test_every_listed_file_exists_and_nothing_unlisted_ships():
    on_disk = set()
    for dirpath, dirs, files in os.walk(SANDBOX):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            on_disk.add(os.path.relpath(os.path.join(dirpath, f), SANDBOX).replace("\\", "/"))
    listed = set(st.KIT) | set(st.EXAMPLES) | {"README.md"}
    assert on_disk == listed


def test_the_kit_names_no_project_it_came_from():
    """A kit that names a project cannot be a template (examples may)."""
    offenders = []
    for rel in st.KIT:
        if rel.endswith("sandbox_input_matrix.json"):
            continue
        with open(os.path.join(SANDBOX, rel), encoding="utf-8") as fh:
            text = fh.read().lower()
        if "openchem" in text:
            offenders.append(rel)
    assert offenders == []


# -- scaffold ---------------------------------------------------------------

def test_scaffold_copies_byte_exact_and_keeps_crlf(tmp_path):
    root, lines = _scaffold(tmp_path)
    assert all(l.startswith("Created ") for l in lines), lines
    for rel in st.KIT:
        with open(os.path.join(SANDBOX, rel), "rb") as a, open(root / rel, "rb") as b:
            assert a.read() == b.read(), rel
    assert b"\r\n" in (root / "tools/sandbox_driver/sandbox.ps1").read_bytes()
    assert not (root / "tools/sandbox_driver/examples").exists()
    assert not any(p.name.endswith(".part") for p in root.rglob("*"))


def test_examples_are_opt_in_and_land_under_the_kit(tmp_path):
    root, lines = _scaffold(tmp_path, examples=True)
    assert (root / "tools/sandbox_driver/examples/openchem/guest/Crawl-Menus.ps1").is_file()
    assert wrote(lines)


def wrote(lines):
    return st.wrote_anything(lines)


def test_scaffold_never_overwrites_anything(tmp_path):
    root, _ = _scaffold(tmp_path)
    edited = root / "tools/sandbox_driver/agent.ps1"
    edited.write_bytes(b"mine")
    cfg = root / st.PROJECT_FILE
    cfg.write_text("{}", encoding="utf-8")
    again = st.scaffold_sandbox_template(TEMPLATES, str(root))
    assert edited.read_bytes() == b"mine" and cfg.read_text() == "{}"
    assert not wrote(again)


def test_a_missing_template_file_is_reported_not_raised(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    lines = st.scaffold_sandbox_template(str(tmp_path / "nowhere"), str(root))
    assert any("could not be read" in l for l in lines)


# -- the one generated file -------------------------------------------------

def test_project_config_is_derived_from_the_folder_and_says_it_is_a_guess(tmp_path):
    root, lines = _scaffold(tmp_path, name="Fancy Tool")
    cfg = json.loads((root / st.PROJECT_FILE).read_text(encoding="utf-8"))
    assert cfg["name"] == "Fancy Tool" and cfg["slug"] == "fancytool"
    assert cfg["exe"] == "FancyTool.exe"
    assert cfg["data_root_env"] == "FANCYTOOL_DATA_ROOT"
    assert cfg["clear_env"] == ["FANCYTOOL_DRIVE", "FANCYTOOL_DRIVE_REPORT"]
    assert cfg["work"].endswith("\\_scratch\\FancyTool-sandbox")
    assert cfg["app"] == cfg["work"] + "\\app"
    assert any("guesses" in l for l in lines)


def test_a_qt_project_also_clears_the_qt_overrides(tmp_path):
    cfg = st.project_config(str(tmp_path / "Q"), "qt")
    assert "QT_QPA_PLATFORM" in cfg["clear_env"]
    assert "QT_QPA_PLATFORM" not in st.project_config(str(tmp_path / "Q"), "tk")["clear_env"]


def test_config_has_every_key_the_kit_reads():
    """The scripts read these by name; a renamed key would fail only in a guest."""
    cfg = st.project_config("C:/x/App")
    scripts = ""
    for rel in ("sandbox.ps1", "agent.ps1", "input.ps1", "guest/Start-App.ps1", "guest/Check-App.ps1",
                "host/sbx_health.py"):
        with open(os.path.join(SANDBOX, "tools/sandbox_driver", rel), encoding="utf-8") as fh:
            scripts += fh.read()
    for key in ("exe", "work", "app", "slug", "data_root_env", "clear_env", "log_stem",
                "crash_pattern", "helper_process", "window_wait_seconds"):
        assert key in cfg
        assert key in scripts, "%s is not named by any kit script" % key


# -- the bar: the scaffolded project's own kit tests pass --------------------

@pytest.mark.parametrize("examples", [False, True])
def test_the_kit_tests_pass_inside_a_scaffolded_project(tmp_path, examples):
    root, _ = _scaffold(tmp_path, examples=examples)
    done = subprocess.run(
        [sys.executable, "-I", "-m", "pytest", "tests/test_sandbox_kit.py", "-q",
         "-p", "no:cacheprovider", "--rootdir", str(root)],
        cwd=str(root), capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-500:]


# -- Doctor ------------------------------------------------------------------

def _probe(**over):
    base = dict(platform="win32", build=26200, which=lambda n: "C:/wsb",
                exists=lambda p: True, system_root="C:/Windows")
    base.update(over)
    return base


def test_doctor_is_silent_for_a_project_without_the_kit(tmp_path):
    assert sandbox_check.audit_windows_sandbox(str(tmp_path), **_probe(platform="linux")) == []


def test_doctor_is_silent_when_the_sandbox_is_usable(tmp_path):
    _scaffold(tmp_path)
    assert sandbox_check.audit_windows_sandbox(str(tmp_path / "Fancy Tool"), **_probe()) == []


@pytest.mark.parametrize("over,needle", [
    (dict(platform="linux"), "not Windows"),
    (dict(build=22631), "older than 26100"),
    (dict(exists=lambda p: False), "WindowsSandbox.exe"),
    (dict(which=lambda n: None), "`wsb`"),
])
def test_doctor_says_blocked_with_the_reason_and_never_a_failure(tmp_path, over, needle):
    root, _ = _scaffold(tmp_path)
    notes = sandbox_check.audit_windows_sandbox(str(root), **_probe(**over))
    text = "\n".join(notes)
    assert "BLOCKED" in text and needle in text
    assert "not an application failure" in text
    assert "violation" not in text.lower()


def test_check_reports_every_reason_not_just_the_first():
    state, reasons = sandbox_check.check(**_probe(build=1, which=lambda n: None,
                                                  exists=lambda p: False))
    assert state == sandbox_check.BLOCKED and len(reasons) == 3


def test_the_doctor_controller_calls_the_check():
    with open(os.path.join(_ROOT, "src", "controllers", "doctor_ctrl.py"), encoding="utf-8") as fh:
        text = fh.read()
    assert "self._log_sandbox_posture(project_path)" in text
    assert "audit_windows_sandbox" in text


# -- wiring ------------------------------------------------------------------

def test_the_gotcha_is_delivered_and_indexed():
    from helpers import lessons_delivery as ld
    assert any(s.source_rel == "gotchas/sandboxed-gui-test-no-real-mouse.md" for s in ld.LESSONS)
    with open(os.path.join(TEMPLATES, "project-baseline.md"), encoding="utf-8") as fh:
        assert "docs/gotchas/sandboxed-gui-test-no-real-mouse.md" in fh.read()


def test_the_gotcha_states_the_measured_facts():
    with open(os.path.join(TEMPLATES, "gotchas", "sandboxed-gui-test-no-real-mouse.md"),
              encoding="utf-8") as fh:
        text = fh.read().lower()
    for phrase in ("host cursor", "post", "touch", "must throw", "mouse left", "processed",
                   "32,768", "is 400"):
        assert phrase in text, phrase


def test_the_readme_does_not_claim_the_combination_works():
    with open(os.path.join(SANDBOX, "README.md"), encoding="utf-8") as fh:
        text = fh.read().lower()
    assert "unproven" in text and "not prototyped" in text or "none prototyped" in text


def test_the_scaffold_controller_and_dialog_are_wired():
    for rel, needle in (("src/controllers/scaffold_ctrl.py", "scaffold_sandbox"),
                        ("src/dialogs/scaffold.py", "scaffold_sandbox=scaffold_sandbox")):
        with open(os.path.join(_ROOT, rel), encoding="utf-8") as fh:
            assert needle in fh.read(), rel
