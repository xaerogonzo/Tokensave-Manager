"""The Qt driver starter, run for real and judged by the rendered smoke judge.

Needs PySide6, which the Manager does not depend on. It is taken from this
interpreter, else from `DRIVE_QT_PYTHON` (any project venv that has it). Without
either these tests SKIP: the Qt starter is then unverified, not passed.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

import pytest

from test_drive_smoke_contract import DRIVE, judge  # noqa: F401  (fixture)

APP = """\
import sys
sys.path.insert(0, sys.argv[1])
import debug_drive_qt as drive
drive.begin()
from PySide6 import QtCore, QtWidgets

app = QtWidgets.QApplication([])
window = QtWidgets.QMainWindow()
tabs = QtWidgets.QTabWidget()
page = QtWidgets.QWidget()
layout = QtWidgets.QVBoxLayout(page)
label = QtWidgets.QLabel("unsaved")
button = QtWidgets.QPushButton("&Save")
button.clicked.connect(lambda: label.setText("Saved"))
layout.addWidget(label)
layout.addWidget(button)
tabs.addTab(QtWidgets.QWidget(), "Other")
tabs.addTab(page, "Results")
window.setCentralWidget(tabs)
if "--warn" in sys.argv:
    QtCore.QTimer.singleShot(700, lambda: QtCore.qWarning("something broke"))
window.show()
driver = drive.start_if_requested(window)
sys.exit(app.exec())
"""


def _qt_python() -> str:
    for candidate in (sys.executable, os.environ.get("DRIVE_QT_PYTHON")):
        if candidate and subprocess.run(
                [candidate, "-c", "import PySide6"], capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        ).returncode == 0:
            return candidate
    pytest.skip("no PySide6 here; set DRIVE_QT_PYTHON to run")


def _run(judge, tmp_path, steps, *extra):
    python = _qt_python()
    app = tmp_path / "app.py"
    app.write_text(APP, encoding="utf-8")
    script = tmp_path / "check.json"
    script.write_text(json.dumps(steps), encoding="utf-8")
    report = tmp_path / "report.json"
    env = dict(os.environ, MYAPP_DRIVE=str(script),
               MYAPP_DRIVE_REPORT=str(report), QT_QPA_PLATFORM="offscreen",
               PYTHONDONTWRITEBYTECODE="1")
    launched = datetime.now(timezone.utc)
    done = subprocess.run(
        [python, str(app), str(DRIVE), *extra], env=env, timeout=90,
        capture_output=True, text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return judge.judge(report, exit_code=done.returncode, timed_out=False,
                       launched_at=launched, script=script)


STEPS = [
    {"do": "panel", "title": "Results"},
    {"do": "click", "text": "Save"},
    {"do": "expect", "id": "saved", "check": "widget_text", "text": "Saved",
     "within_ms": 1000},
    {"do": "shot", "path": "window.png"},
    {"do": "expect_clean", "settle_ms": 600},
    {"do": "quit"},
]


def test_a_good_qt_run_passes_and_writes_the_picture(judge, tmp_path):
    result = _run(judge, tmp_path, STEPS)
    assert result.ok, result.text()
    assert (tmp_path / "window.png").read_bytes().startswith(b"\x89PNG")


def test_a_qt_warning_during_the_drive_fails_expect_clean(judge, tmp_path):
    result = _run(judge, tmp_path, STEPS, "--warn")
    assert not result.ok
    assert "expect_clean" in result.text()


def test_a_misspelt_expect_key_fails_the_run(judge, tmp_path):
    result = _run(judge, tmp_path, [
        {"do": "expect", "id": "x", "check": "widget_text", "txt": "Saved"},
        {"do": "expect_clean", "settle_ms": 50}, {"do": "quit"}])
    assert not result.ok
    assert "unknown expect key" in result.text()
