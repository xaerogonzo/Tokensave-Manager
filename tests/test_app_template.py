"""The app foundations a new project is offered: they run, and they isolate."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import app_template, drive_template

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = str(ROOT / "templates")
APP = ROOT / "templates" / "app"


@pytest.fixture
def modules(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(APP))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "local"))
    monkeypatch.delenv("MYAPP_DATA_ROOT", raising=False)
    for name in ("app_paths", "app_logging"):
        sys.modules.pop(name, None)
    import app_logging
    import app_paths
    yield app_paths, app_logging
    for name in ("app_paths", "app_logging"):
        sys.modules.pop(name, None)


def test_the_shipped_files_are_exactly_the_scaffolded_files():
    on_disk = {n for n in os.listdir(APP) if not n.startswith(("_", "."))}
    assert on_disk == set(app_template.FILES)


def test_scaffolding_copies_once_and_leaves_an_edit_alone(tmp_path):
    first = app_template.scaffold_app_template(TEMPLATES, str(tmp_path))
    assert drive_template.wrote_anything(first)
    target = tmp_path / "app_template" / "app_paths.py"
    target.write_text("# mine\n", encoding="utf-8")
    second = app_template.scaffold_app_template(TEMPLATES, str(tmp_path))
    assert not drive_template.wrote_anything(second)
    assert target.read_text(encoding="utf-8") == "# mine\n"


def test_the_data_root_order_is_override_then_pointer_then_default(
        modules, tmp_path, monkeypatch):
    paths, _ = modules
    default = paths.default_data_root()
    assert paths.data_root() == default
    paths.set_data_root(tmp_path / "moved")
    assert paths.data_root() == (tmp_path / "moved").resolve()
    monkeypatch.setenv("MYAPP_DATA_ROOT", str(tmp_path / "override"))
    assert paths.data_root() == tmp_path / "override"
    monkeypatch.delenv("MYAPP_DATA_ROOT")
    paths.set_data_root(None)
    assert paths.data_root() == default


def test_one_failure_with_changing_numbers_is_logged_a_few_times_only(modules):
    _, logs = modules
    gate = logs.CollapseRepeats(keep=3)

    def record(text, line=10):
        return logging.LogRecord("x", logging.ERROR, "f.py", line, text, None, None)

    passed = [gate.filter(record("atoms [%d, %d]" % (i, i + 1))) for i in range(6)]
    assert passed == [True, True, True, False, False, False]
    assert gate.filter(record("atoms [1, 2]", line=99)), "another place is another failure"


def test_configure_logging_writes_the_file_and_records_an_uncaught_exception(
        modules, monkeypatch):
    _, logs = modules
    root = logging.getLogger()
    before, level = list(root.handlers), root.level
    monkeypatch.setattr(sys, "excepthook", lambda *a: None)
    try:
        path = logs.configure_logging()
        try:
            raise ValueError("boom")
        except ValueError:
            sys.excepthook(*sys.exc_info())
        assert "boom" in Path(path).read_text(encoding="utf-8")
    finally:
        for handler in [h for h in root.handlers if h not in before]:
            root.removeHandler(handler)
            handler.close()
        root.setLevel(level)


def test_the_conftest_starter_keeps_a_test_out_of_the_real_folder(tmp_path):
    project = tmp_path / "proj"
    (project / "tests").mkdir(parents=True)
    shutil.copy(APP / "app_paths.py", project / "app_paths.py")
    shutil.copy(APP / "conftest_starter.py", project / "tests" / "conftest.py")
    (project / "tests" / "test_where.py").write_text(
        "import app_paths\n"
        "def test_where(isolated_data):\n"
        "    assert app_paths.data_root() == isolated_data\n",
        encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(project))
    env.pop("MYAPP_DATA_ROOT", None)
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=project, env=env, capture_output=True, text=True, timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stdout + done.stderr
