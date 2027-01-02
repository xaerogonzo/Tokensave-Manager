"""The reusable sandbox kit's host side: protocol, log reading, process verdicts, report, input matrix.

None of this starts a sandbox and none of it knows the application under test (tools/sandbox_driver/README.md
says which files are the kit). What is held is that the kit fails closed: a stale, foreign or altered answer is
refused, a kill by the harness is not called a crash, a PASS without its postcondition is not a PASS, a real
logged ERROR is never lost to log rotation, and an input mode that cannot do something refuses instead of
quietly doing nothing. The tests run against the host modules by path, so the same file runs unchanged from a
project that imported the kit.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "tools" / "sandbox_driver" / "host"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HOST / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


protocol = _load("sbx_protocol")
health = _load("sbx_health")
report = _load("sbx_report")
input_matrix = _load("sbx_input")


# --- protocol -------------------------------------------------------------------------------------


def _result(body, **over):
    base = {"run": "r1", "seq": 3, "sha256": protocol.body_hash(body), "status": "ok", "output": "x"}
    base.update(over)
    return json.dumps(base)


def test_a_script_round_trips_and_its_body_hash_is_checked():
    text = protocol.make_script("r1", 3, "Click 1 2\r\nShot a", timeout=30, desc="d")
    script = protocol.parse_script(text)
    assert (script.run, script.seq, script.timeout) == ("r1", 3, 30)
    with pytest.raises(ValueError, match="hash"):
        protocol.parse_script(text + "; Remove-Item C:\\")


@pytest.mark.parametrize("text", ["Click 1 2", "# SBX not json\nx", '# SBX {"run":"r"}\nx'])
def test_a_script_without_a_usable_header_is_refused(text):
    with pytest.raises(ValueError):
        protocol.parse_script(text)


def test_only_the_answer_to_this_run_step_and_script_is_accepted():
    body = "Shot a"
    assert protocol.accept_result("r1", 3, body, _result(body))[0]["output"] == "x"
    for raw, reason in (
        (_result(body, run="old"), "run"),
        (_result(body, seq=2), "step"),
        (_result("Shot b"), "different script"),
        (_result(body, status="weird"), "status"),
        ("{not json", "malformed"),
        ("[1]", "not an object"),
    ):
        result, why = protocol.accept_result("r1", 3, body, raw)
        assert result is None and reason in why


def test_a_timeout_is_worded_by_what_the_guest_had_written():
    assert protocol.is_started(set(), 4) == "never-started"
    assert protocol.is_started({"4.start"}, 4) == "started-and-hung"
    assert protocol.is_started({"4.start", "4.done"}, 4) == "finished"


# --- log reading ----------------------------------------------------------------------------------

LINE = "2027-01-01 10:00:0{n} {level:<8} pkg.ui [MainThread] {msg}\n"


def _line(n, level, msg):
    return LINE.format(n=n, level=level, msg=msg)


def test_a_traceback_belongs_to_its_record_and_classification_is_by_level_and_cause():
    text = _line(1, "ERROR", "boom\nTraceback (most recent call last):\n  File x\nValueError: no") + _line(2, "WARNING", "careful")
    text = text.replace("boom\nTrace", "boom\nTrace")  # one record, continuation lines follow
    recs = health.parse_records(text)
    assert [r.level for r in recs] == ["ERROR", "WARNING"]
    assert "ValueError" in recs[0].message
    assert health.classify_record(recs[0]) == "error"
    assert health.classify_record(recs[1]) == "warning"
    offline = health.parse_records(_line(3, "ERROR", "ConnectionError: Max retries exceeded"))[0]
    assert health.classify_record(offline) == "expected_offline"
    tool = health.parse_records(_line(4, "ERROR", "ORCA is not installed"))[0]
    assert health.classify_record(tool) == "missing_tool"
    # the raw text is kept whatever the class
    assert "Max retries" in offline.raw


def test_the_cursor_never_repeats_a_record_and_follows_a_rotation(tmp_path):
    log = tmp_path / "app.log"
    log.write_text(_line(1, "INFO", "start") + _line(2, "ERROR", "first"), encoding="utf-8")
    cursor = health.LogCursor(tmp_path)
    assert [r.message for r in cursor.poll()] == ["start", "first"]
    assert cursor.poll() == []

    with log.open("a", encoding="utf-8") as handle:
        handle.write(_line(3, "ERROR", "second"))
    assert [r.message for r in cursor.poll()] == ["second"]

    # rotation: the content moves to .1 and a new file begins; the old records are not re-read,
    # and the records written to the new file are not lost
    log.rename(tmp_path / "app.log.1")
    log.write_text(_line(4, "ERROR", "after rotation"), encoding="utf-8")
    assert [r.message for r in cursor.poll()] == ["after rotation"]


def test_a_truncated_log_is_read_again_from_its_start(tmp_path):
    log = tmp_path / "app.log"
    log.write_text(_line(1, "INFO", "a" * 400), encoding="utf-8")
    cursor = health.LogCursor(tmp_path)
    cursor.poll()
    log.write_text(_line(2, "ERROR", "short"), encoding="utf-8")
    assert [r.message for r in cursor.poll()] == ["short"]


def test_a_line_still_being_written_waits_for_its_newline(tmp_path):
    log = tmp_path / "app.log"
    log.write_text(_line(1, "ERROR", "whole") + "2027-01-01 10:00:02 ERROR    x [t] par", encoding="utf-8")
    cursor = health.LogCursor(tmp_path)
    assert [r.message for r in cursor.poll()] == ["whole"]
    with log.open("a", encoding="utf-8") as handle:
        handle.write("tial\n")
    assert [r.message for r in cursor.poll()] == ["partial"]


def test_an_error_turned_into_info_stops_being_an_error():
    """The mutation check: the detector must depend on the level, not on the word 'error'."""
    as_error = health.parse_records(_line(1, "ERROR", "real failure"))[0]
    as_info = health.parse_records(_line(1, "INFO", "real failure"))[0]
    assert health.classify_record(as_error) == "error"
    assert health.classify_record(as_info) == "none"


# --- process verdicts -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "verdict"),
    [
        (dict(alive=True, responsive=True, exit_code=None, harness_killed=False, crash_artifacts=[]), "ok"),
        (dict(alive=True, responsive=False, exit_code=None, harness_killed=False, crash_artifacts=[]), "hang"),
        (dict(alive=True, responsive=None, exit_code=None, harness_killed=False, crash_artifacts=[]), "unknown"),
        (dict(alive=False, responsive=None, exit_code=1, harness_killed=True, crash_artifacts=["x.dmp"]), "harness_killed"),
        (dict(alive=False, responsive=None, exit_code=0, harness_killed=False, crash_artifacts=[]), "process_exit"),
        (dict(alive=False, responsive=None, exit_code=0xC0000005, harness_killed=False, crash_artifacts=[]), "crash"),
        (dict(alive=False, responsive=None, exit_code=1, harness_killed=False, crash_artifacts=["a.dmp"]), "crash"),
    ],
)
def test_process_verdicts_never_call_a_harness_kill_a_crash(kwargs, verdict):
    assert health.classify_process(**kwargs) == verdict


# --- report ---------------------------------------------------------------------------------------


def test_a_pass_needs_its_postcondition():
    assert report.final_status({"status": "PASS", "postcondition_met": True}) == "PASS"
    assert report.final_status({"status": "PASS"}) == "UNJUDGED"
    assert report.final_status({"status": "PASS", "postcondition_met": "yes"}) == "UNJUDGED"
    assert report.final_status({"status": "nonsense"}) == "UNJUDGED"
    assert report.final_status({}) == "UNJUDGED"


def test_the_report_keeps_bugs_notes_driver_problems_and_expectations_apart():
    err = {"class": "error", "raw": "2027-01-01 10:00:01 ERROR x [t] boom"}
    off = {"class": "expected_offline", "raw": "2027-01-01 10:00:02 ERROR x [t] ConnectionError"}
    events = [
        {"step": "1", "command_id": "a", "status": "FAIL", "observed": "dialog did not open", "screenshot": "s1.png"},
        {"step": "2", "command_id": "b", "status": "PASS", "postcondition_met": True, "log_records": [err]},
        {"step": "3", "command_id": "c", "status": "DRIVER_ERROR", "observed": "target was disabled; action was not performed"},
        {"step": "4", "command_id": "d", "status": "EXPECTED_OFFLINE", "log_records": [off]},
        {"step": "5", "command_id": "e", "status": "PASS"},
        {"step": "6", "command_id": "f", "status": "PASS", "postcondition_met": True},
        {"step": "7", "command_id": "g", "status": "UNJUDGED", "kind": "usability", "observed": "no reason shown for disabled entry"},
    ]
    text = report.render(events, {"run": "r1", "commit": "abc"})
    bugs = text.split("## Bugs")[1].split("## Usability")[0]
    assert "#### 1:" in bugs and "#### 2:" in bugs  # a PASS whose log gained a real error is a bug
    assert "#### 3:" not in bugs
    assert "#### 7:" in text.split("## Usability notes")[1].split("## Driver")[0]
    assert "#### 3:" in text.split("## Driver problems")[1].split("## Blocked")[0]
    assert "#### 5:" in text.split("## Unjudged")[1].split("## Expected")[0]  # a PASS with no evidence
    assert "#### 4:" in text.split("## Expected")[1]
    assert "abc" in text and "not recorded" in text  # identity shown, missing fields said to be missing


def test_a_report_with_no_events_reports_nothing_passed():
    text = report.render([], {})
    assert "total | 0" in text and "Passed (0)" in text


def test_unreadable_event_lines_become_unjudged_not_dropped(tmp_path):
    path = tmp_path / "events.jsonl"
    path.write_text('{"step": "1", "status": "FAIL"}\nnot json\n', encoding="utf-8")
    events = report.read_events(path)
    assert [report.final_status(e) for e in events] == ["FAIL", "UNJUDGED"]


#: Commands registered for a shortcut that no menu offers. Shortcut-only commands: they need the keyboard crawl, not the menu crawl.

# --- input fidelity -------------------------------------------------------------------------------

MATRIX = json.loads((ROOT / "tests" / "fixtures" / "sandbox_input_matrix.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("entry", MATRIX, ids=lambda e: e["mode"])
def test_the_measured_input_matrix_holds_for_each_mode(entry):
    """What a plain window received in the sandbox (measured 2027-01-01) is what each mode is documented to do."""
    verdicts = input_matrix.judge(entry["mode"], entry["rows"])
    assert [v for v in verdicts if v.verdict == "broken"] == []


def _post_rows():
    return [dict(r) for r in next(e for e in MATRIX if e["mode"] == "post")["rows"]]


def test_a_wheel_that_never_arrived_is_a_regression():
    rows = _post_rows()
    for row in rows:
        if row["action"] == "wheel up":
            row["received"] = "enter move leave"
    broken = [v.action for v in input_matrix.judge("post", rows) if v.verdict == "broken"]
    assert broken == ["wheel up"]


def test_a_modifier_that_did_not_reach_the_click_is_a_regression():
    rows = _post_rows()
    for row in rows:
        if row["action"] == "ctrl+click":
            row["received"] = row["received"].replace(".Control", "")
    assert [v.action for v in input_matrix.judge("post", rows) if v.verdict == "broken"] == ["ctrl+click"]


def test_a_mode_must_refuse_what_it_cannot_do_not_do_nothing():
    """A hover that quietly does nothing is how a hover test passes without hovering."""
    rows = [dict(r) for r in next(e for e in MATRIX if e["mode"] == "touch")["rows"]]
    for row in rows:
        if row["action"] == "wheel up":
            row["refused"], row["received"] = "", ""
    assert [v.action for v in input_matrix.judge("touch", rows) if v.verdict == "broken"] == ["wheel up"]


def test_a_documented_limit_that_lifts_is_reported_as_news_not_as_a_pass():
    rows = _post_rows()
    for row in rows:
        if row["action"].startswith("drag and drop"):
            row["received"] = "drag-start drag-enter dropped"
    lifted = [v.action for v in input_matrix.judge("post", rows) if v.verdict == "limit-lifted"]
    assert lifted == ["drag and drop (OLE)"]
    assert "no longer applies" in input_matrix.summary(input_matrix.judge("post", rows))


def test_an_unknown_mode_has_no_expectations_and_is_never_a_pass():
    assert {v.verdict for v in input_matrix.judge("telepathy", [{"action": "left click", "received": "down up"}])} == {"broken"}


# --- the kit stays a kit ----------------------------------------------------------------------------


def _export_module():
    spec = importlib.util.spec_from_file_location("export_kit", ROOT / "tools" / "sandbox_driver" / "export_kit.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["export_kit"] = module
    spec.loader.exec_module(module)
    return module


#: The export and example checks only make sense in the project the kit is maintained in: an exported copy has no examples.
source_only = pytest.mark.skipif(
    not (ROOT / "tools" / "sandbox_driver" / "guest" / "Crawl-Menus.ps1").is_file(),
    reason="the project the kit is maintained in only (an exported copy keeps its examples under examples/)",
)


@source_only
def test_no_kit_file_names_the_project_it_came_from():
    """Only sandbox-project.json and the examples may: a kit that names a project cannot be a template."""
    export_kit = _export_module()
    project = json.loads((ROOT / "tools" / "sandbox_driver" / "sandbox-project.json").read_text(encoding="utf-8"))
    words = {project["slug"].lower(), project["name"].lower().split()[0]}
    offenders = []
    for rel in export_kit.KIT:
        text = (ROOT / rel).read_text(encoding="utf-8").lower()
        offenders += [f"{rel}: {word}" for word in words if word in text]
    assert offenders == []


@source_only
def test_every_kit_and_example_file_exists():
    export_kit = _export_module()
    assert [rel for rel in export_kit.KIT + export_kit.EXAMPLES if not (ROOT / rel).is_file()] == []


@source_only
def test_an_exported_kit_is_self_contained_and_its_own_tests_pass(tmp_path):
    """Export into an empty folder and run the kit's tests THERE: nothing may reach back into this repository."""
    import subprocess

    export_kit = _export_module()
    export_kit.export(tmp_path)
    template = json.loads((tmp_path / "tools" / "sandbox_driver" / "sandbox-project.json").read_text(encoding="utf-8"))
    assert template["slug"] == "myapp"  # the template, not this project's values
    slug = json.loads((ROOT / "tools" / "sandbox_driver" / "sandbox-project.json").read_text(encoding="utf-8"))["slug"]
    assert (tmp_path / "tools" / "sandbox_driver" / "examples" / slug / "guest" / "Crawl-Menus.ps1").is_file()
    done = subprocess.run(
        [sys.executable, "-I", "-m", "pytest", "tests/test_sandbox_kit.py", "-q", "-p", "no:cacheprovider", "--rootdir", str(tmp_path)],
        cwd=tmp_path, capture_output=True, text=True, timeout=300,
    )
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-500:]


@source_only
def test_export_refuses_to_overwrite_without_force(tmp_path):
    export_kit = _export_module()
    export_kit.export(tmp_path, examples=False)
    with pytest.raises(FileExistsError):
        export_kit.export(tmp_path, examples=False)
    export_kit.export(tmp_path, examples=False, force=True)
