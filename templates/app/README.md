# App foundations

Copied into a new project by TokenSave Manager, once. Yours to edit: move the
files into your package and set `APP_NAME` / `ENV_PREFIX`. Standard library only.

| File | What it is |
|---|---|
| `app_paths.py` | The one answer to "where does this app keep its data", with an environment override and a movable location. |
| `app_logging.py` | A rotating file log, one definition of "the same failure" so it cannot fill the log, and uncaught exceptions recorded. |
| `conftest_starter.py` | Save as `tests/conftest.py`: every test gets a throwaway data folder, so a run never touches your real one. |

## Why these three

- **A failure you cannot read afterwards cannot be diagnosed.** OpenChem Studio
  had no file log until an install failed and left no record anywhere.
- **The same defect logs a different message every time** (indices, ids), so
  repeats are matched on where it happened, not what it said.
- **Data does not belong in the install folder.** An upgrade or uninstall replaces
  that folder. The installer release starter reads `data_root.txt`, which
  `set_data_root` writes, and never deletes a folder someone chose elsewhere.
- **`ENV_PREFIX` must match** the live driver's (`drive_core.ENV_PREFIX`) and the
  release starters', or a driven or smoke run uses your real data.
