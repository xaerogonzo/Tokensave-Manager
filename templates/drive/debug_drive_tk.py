"""Script the running app, for checks that need the REAL window (Tk skeleton).

Copied into a NEW project by TokenSave Manager. Set `drive_core.ENV_PREFIX`, then
grow the steps for your own widgets. The evidence machinery is `drive_core.py` and
`drive_ledger.py` beside this file; read `README.md` first.

    MYAPP_DRIVE=<script.json>  python app.py

    [
      {"do": "click",        "text": "Save"},
      {"do": "expect",       "id": "saved", "check": "widget_text",
                              "text": "Saved", "within_ms": 3000},
      {"do": "expect_clean", "settle_ms": 1000},
      {"do": "shot",         "path": "saved.png"},
      {"do": "log_report"},
      {"do": "quit"}
    ]

Wire it in two places in your `App.__init__`:

    import debug_drive_tk as debug_drive
    debug_drive.begin(self)              # FIRST thing a Tk root allows
    ...                                  # build the window
    self._driver = debug_drive.start_if_requested(self)   # LAST, and keep it

Drive the window from INSIDE the process. Never with the mouse: it needs focus for
every step, makes the machine unusable for the run, and a stray click lands in
another application.
"""

from __future__ import annotations

import tkinter as tk

import drive_core
import drive_ledger
import window_capture

data_root = drive_core.data_root
_LEDGER = None


def begin(app=None) -> None:
    """Listen from launch, so startup diagnostics are on the record."""
    global _LEDGER
    if not drive_core.script_path() or _LEDGER is not None:
        return
    _LEDGER = drive_ledger.Ledger()
    _LEDGER.install()
    if app is not None:
        _LEDGER.install_tk(app)


def start_if_requested(app):
    script = drive_core.script_path()
    steps = drive_core.load_steps(script) if script else None
    if steps is None:
        return None
    driver = Driver(app, steps, ledger=_LEDGER, script=script)
    driver.start()
    return driver


def _walk(widget):
    yield widget
    try:
        children = widget.winfo_children()
    except tk.TclError:
        return
    for child in children:
        yield from _walk(child)


def _text(widget) -> str:
    try:
        return str(widget.cget("text"))
    except (tk.TclError, AttributeError):
        return ""


class Driver(drive_core.DriverCore):
    def _after(self, ms, callback) -> None:
        self._app.after(ms, callback)

    def _texts(self):
        return (_text(w) for w in _walk(self._app))

    def _buttons(self):
        for widget in _walk(self._app):
            if hasattr(widget, "invoke"):
                yield _text(widget), widget.invoke

    def _capture(self, path):
        self._app.update_idletasks()
        return window_capture.capture_window(
            window_capture.hwnd_for(self._app), path)

    def _close_window(self) -> None:
        try:
            self._app.destroy()
        except tk.TclError:
            pass
