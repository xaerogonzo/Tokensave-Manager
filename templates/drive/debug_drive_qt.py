"""Script the running app, for checks that need the REAL window (PySide6 skeleton).

Copied into a NEW project by TokenSave Manager. Set `drive_core.ENV_PREFIX`, then
grow the steps for your own widgets. The evidence machinery is `drive_core.py` and
`drive_ledger.py` beside this file; read `README.md` first.

    MYAPP_DRIVE=<script.json>  python app.py

    [
      {"do": "panel",        "title": "Results"},
      {"do": "click",        "text": "Save"},
      {"do": "expect",       "id": "saved", "check": "widget_text",
                              "text": "Saved", "within_ms": 3000},
      {"do": "expect_clean", "settle_ms": 1000},
      {"do": "shot",         "path": "saved.png"},
      {"do": "quit"}
    ]

Wire it in two places:

    import debug_drive_qt as debug_drive
    debug_drive.begin()                  # before the QApplication is built
    ...                                  # build and show the window
    driver = debug_drive.start_if_requested(window)   # LAST, and KEEP it
    sys.exit(app.exec())

A Qt exception raised in a slot goes to `sys.excepthook`, which the ledger hooks;
Qt's own warnings arrive on the message handler hooked here.

Adapted from the drivers of OpenChem Studio and Fortuna Lab. Three of their
rules: arm timers with the WINDOW as context (Qt then cancels the chain if the
window dies), pass a bound method rather than a lambda holding the driver, and
keep the driver referenced -- a collected one strands the run.
"""

from __future__ import annotations

import traceback

from PySide6 import QtCore, QtGui, QtWidgets

import drive_core
import drive_ledger

data_root = drive_core.data_root
_LEDGER = None


def begin() -> None:
    """Listen from launch, so startup diagnostics are on the record."""
    global _LEDGER
    if not drive_core.script_path() or _LEDGER is not None:
        return
    _LEDGER = drive_ledger.Ledger()
    _LEDGER.install()
    _hook_qt_messages(_LEDGER)


def _hook_qt_messages(ledger) -> None:
    previous = None

    def handler(kind, context, message):
        try:
            if kind in (QtCore.QtMsgType.QtWarningMsg,
                        QtCore.QtMsgType.QtCriticalMsg,
                        QtCore.QtMsgType.QtFatalMsg):
                ledger.record(drive_ledger.APPLICATION_WARNING, "qt", "WARNING",
                              "qt|%s" % message.strip()[:200], message)
        except Exception:                                    # noqa: BLE001
            traceback.print_exc()       # never raise into Qt
        if previous is not None:
            previous(kind, context, message)
        else:                           # keep what Qt's default would print
            drive_core.say(message)

    previous = QtCore.qInstallMessageHandler(handler)


def start_if_requested(window):
    script = drive_core.script_path()
    steps = drive_core.load_steps(script) if script else None
    if steps is None:
        return None
    driver = Driver(window, steps, ledger=_LEDGER, script=script)
    driver.start()
    return driver


def _plain(label: str) -> str:
    return label.replace("&", "")          # "&Save" is shown as "Save"


class Driver(drive_core.DriverCore):
    def _after(self, ms, callback) -> None:
        QtCore.QTimer.singleShot(ms, self._app, callback)

    def _widgets(self):
        yield self._app
        yield from self._app.findChildren(QtWidgets.QWidget)

    def _texts(self):
        for widget in self._widgets():
            if not widget.isVisibleTo(self._app) and widget is not self._app:
                continue
            for name in ("text", "toPlainText", "title", "currentText"):
                read = getattr(widget, name, None)
                if callable(read):
                    value = read()
                    if isinstance(value, str) and value:
                        yield _plain(value)

    def _buttons(self):
        for button in self._app.findChildren(QtWidgets.QAbstractButton):
            if button.isEnabled() and button.isVisibleTo(self._app):
                yield _plain(button.text()), button.click
        for action in self._app.findChildren(QtGui.QAction):
            if action.isEnabled() and action.isVisible():
                yield _plain(action.text()), action.trigger

    def _do_panel(self, step) -> None:
        """Bring a dock or a tab to the front by its title."""
        want = str(step.get("title", "")).strip().lower()
        for dock in self._app.findChildren(QtWidgets.QDockWidget):
            if want and want in _plain(dock.windowTitle()).lower():
                dock.show()
                dock.raise_()
                return
        for tabs in self._app.findChildren(QtWidgets.QTabWidget):
            for index in range(tabs.count()):
                if want and want in _plain(tabs.tabText(index)).lower():
                    tabs.setCurrentIndex(index)
                    return
        raise LookupError("no dock or tab matching %r" % want)

    def _capture(self, path):
        image = self._app.grab()
        if image.isNull() or not image.save(path, "PNG"):
            return False, "could not render or save the window"
        return True, "%dx%d" % (image.width(), image.height())

    def _close_window(self) -> None:
        self._app.close()
