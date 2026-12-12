"""The drive starter and the `frozen-smoke` release starter must fit each other.

Each was tested alone and they disagreed: the driver ignored the report path the
launcher set and wrote none of the fields the judge requires, so a project that
adopted both failed every smoke run. These tests run the REAL Tk starter in a
child process and hand its report to the RENDERED judge.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from helpers import release_starters as rs

ROOT = Path(__file__).resolve().parent.parent
DRIVE = ROOT / "templates" / "drive"

APP = """\
import sys, tkinter as tk
sys.path.insert(0, sys.argv[1])
import debug_drive_tk as drive

app = tk.Tk()
drive.begin(app)
tk.Button(app, text="Save").pack()
driver = drive.start_if_requested(app)
app.mainloop()
"""


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def judge(tmp_path):
    values, problems = rs.resolve_values(
        {"PRODUCT_NAME": "Demo", "ARTIFACT_PREFIX": "MyApp", "REPO": "me/demo"})
    assert not problems, problems
    assert values["ENV_PREFIX"] == "MYAPP", "the driver's default prefix"
    starter = rs.by_name("frozen-smoke")
    text, missing = rs.render(
        rs._read(str(ROOT / "templates"), starter.source_rel), values)
    assert not missing
    path = tmp_path / "frozen_smoke.py"
    path.write_text(text, encoding="utf-8")
    yield _load(path, "rendered_frozen_smoke")
    sys.modules.pop("rendered_frozen_smoke", None)


def _run(judge, tmp_path, steps):
    app = tmp_path / "app.py"
    app.write_text(APP, encoding="utf-8")
    script = tmp_path / "check.json"
    script.write_text(json.dumps(steps), encoding="utf-8")
    report = tmp_path / "elsewhere" / "report.json"
    report.parent.mkdir()
    env = dict(os.environ, MYAPP_DRIVE=str(script),
               MYAPP_DRIVE_REPORT=str(report))
    launched = datetime.now(timezone.utc)
    done = subprocess.run(
        [sys.executable, str(app), str(DRIVE)], env=env, timeout=60,
        capture_output=True, text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if "no display name" in done.stderr:
        pytest.skip("no display for Tk")
    return judge.judge(report, exit_code=done.returncode, timed_out=False,
                       launched_at=launched, script=script)


def _script(text):
    return [{"do": "expect", "id": "button", "check": "widget_text",
             "text": text, "within_ms": 500},
            {"do": "expect_clean", "settle_ms": 100},
            {"do": "quit"}]


def test_a_good_run_of_the_starter_passes_the_rendered_judge(judge, tmp_path):
    result = _run(judge, tmp_path, _script("Save"))
    assert result.ok, result.text()


def test_a_failed_expectation_is_refused_with_its_name(judge, tmp_path):
    result = _run(judge, tmp_path, _script("Nowhere"))
    assert not result.ok
    assert "button" in result.text()


def test_an_unknown_step_is_refused(judge, tmp_path):
    result = _run(judge, tmp_path,
                  [{"do": "nonsense"}, {"do": "expect_clean", "settle_ms": 50},
                   {"do": "quit"}])
    assert not result.ok
    assert "driver failures" in result.text()


def test_the_isolated_runner_gives_a_private_data_folder_and_judges(tmp_path):
    runner = _load(DRIVE / "run_isolated.py", "template_run_isolated")
    app = tmp_path / "fake.py"
    app.write_text(
        "import json, os, pathlib\n"
        "root = os.environ['X_DATA_ROOT']\n"
        "pathlib.Path(os.environ['X_DRIVE_REPORT']).write_text("
        "json.dumps({'verdict': 'PASS' if os.path.isdir(root) else 'FAIL'}))\n",
        encoding="utf-8")
    script = tmp_path / "s.json"
    script.write_text("[]", encoding="utf-8")
    ok, reason = runner.run(script, [sys.executable, str(app)], "X", timeout=60)
    assert ok, reason
    silent = runner.run(script, [sys.executable, "-c", "pass"], "X", timeout=60)
    assert silent[0] is False, "a run that writes no report must not pass"
    sys.modules.pop("template_run_isolated", None)
