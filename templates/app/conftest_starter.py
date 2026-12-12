"""Save as `tests/conftest.py`. No test may read or write your real data folder.

Set ENV_PREFIX to the one in `app_paths.py`, and make `app_paths` importable.
"""

from __future__ import annotations

import os

import pytest

ENV_PREFIX = "MYAPP"
_VARIABLE = ENV_PREFIX + "_DATA_ROOT"


@pytest.fixture(scope="session", autouse=True)
def _isolated_data_for_wider_scopes(tmp_path_factory):
    """Module and session fixtures are built BEFORE any per-test redirection."""
    previous = os.environ.get(_VARIABLE)
    os.environ[_VARIABLE] = str(tmp_path_factory.mktemp("data"))
    yield
    if previous is None:
        os.environ.pop(_VARIABLE, None)
    else:
        os.environ[_VARIABLE] = previous


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    """A fresh folder per test, so one test's settings cannot reach the next."""
    folder = tmp_path / "data"
    folder.mkdir()
    monkeypatch.setenv(_VARIABLE, str(folder))
    return folder
