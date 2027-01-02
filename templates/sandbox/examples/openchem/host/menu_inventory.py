"""Dump every menu command with its menu path, for the sandbox crawl to read.

    QT_QPA_PLATFORM=offscreen uv run --no-sync python tools/sandbox_driver/host/menu_inventory.py OUT.json

Builds the real `MainWindow` the way `tests/test_menu_layout.py` does and walks it with
`app/menu_layout.walk` (an action offered from two menus is reported at its first home). Nothing is
triggered. `enabled` is the state of the bare window with no project, so it is an observation, not part
of the command's identity: the tests compare `id`, `label` and `default` with
`tests/fixtures/menu_commands.json` and leave `path` and `enabled` free.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))


def inventory(window) -> list[dict]:
    """One row per command in menu order. `window` is a built `MainWindow`."""
    from openchem.app import menu_layout

    registry = window._shortcuts
    id_of = {id(action): command_id for command_id, action in registry._actions.items()}
    rows = []
    for path, action in menu_layout.walk(window.menuBar()):
        command_id = id_of.get(id(action))
        rows.append({
            "id": command_id,  # None: a menu entry that is not a registered command (it is still crawled)
            "path": path,
            "label": menu_layout.label_of(action),
            "default_shortcut": registry._defaults.get(command_id, "") if command_id else "",
            "current_shortcut": action.shortcut().toString(),
            "enabled": action.isEnabled(),
            "checkable": action.isCheckable(),
            "tooltip": action.toolTip() if action.toolTip() != action.text() else "",
            "status_tip": action.statusTip(),
        })
    return rows


def build_and_dump(out: Path) -> list[dict]:
    from PySide6.QtWidgets import QApplication

    from openchem.app.main_window import MainWindow
    from openchem.app.session import SessionManager
    from openchem.app.settings import Settings
    from openchem.bootstrap import build_service_container

    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        services = build_service_container()
        settings = Settings(services.event_bus)
        settings.set("plugins/project_directory", str(Path(tmp) / "none"))
        settings.set("plugins/user_directory", str(Path(tmp) / "none2"))
        window = MainWindow(services, settings, SessionManager())
        rows = inventory(window)
        window.close()
    out.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    del app
    return rows


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("menu_inventory.json")
    print(f"{len(build_and_dump(target))} commands -> {target}")
