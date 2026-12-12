"""app_template — the app foundations, scaffolded into NEW projects.

Data folder, file log and test isolation: the three things every project in the
fleet built late, after a failure nobody could read or a test run that touched
real settings. Same lifecycle as the live driver (`helpers/drive_template`):
copied once, never refreshed, never overwritten.
"""

from __future__ import annotations

from helpers.drive_template import copy_once

SOURCE_DIR = "app"
DEST_DIR = "app_template"

#: The whole template, by name. No directory walk.
FILES = ("README.md", "app_paths.py", "app_logging.py", "conftest_starter.py")


def scaffold_app_template(template_dir: str, project_root: str) -> "list[str]":
    """Copy the foundations into `<project_root>/app_template/`."""
    return copy_once(template_dir, SOURCE_DIR, project_root, DEST_DIR, FILES)
