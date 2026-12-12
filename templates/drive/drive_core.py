"""The toolkit-neutral half of the live driver: steps, expectations, report, exit.

`debug_drive_tk.py` and `debug_drive_qt.py` subclass `DriverCore` and supply only
what touches widgets. Every rule that makes a run evidence lives here once, so a
fix reaches both toolkits. Read `README.md` for why each rule exists.

Three environment variables, all starting with `ENV_PREFIX`: `_DRIVE` names the
script, `_DRIVE_REPORT` where to write the report (default: beside the script),
`_DATA_ROOT` a private data folder the APP should use (see `data_root`). The
release starter `frozen-smoke` sets all three.
"""

from __future__ import annotations

import atexit
import json
import os
import sys
import threading
import time
from pathlib import Path

import drive_ledger

#: Rename for your app; it must match the release starters' ENV_PREFIX.
ENV_PREFIX = "MYAPP"

_DEFAULT_AFTER_MS = 400

#: What an `expect` step may say. A typo must not silently assert nothing.
_EXPECT_KEYS = {"do", "id", "check", "text", "within_ms", "after_ms"}


def say(message: str) -> None:
    """Print without the console's encoding being able to stop the run.

    A cp1252 console cannot encode a check mark, and the UnicodeEncodeError would
    be raised inside a step, escape the timer chain, and look exactly like the app
    hanging: a diagnostic dying on the glyphs of the thing it diagnoses.
    """
    try:
        print(message, flush=True)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(message.encode(enc, "replace").decode(enc), flush=True)


def data_root() -> "str | None":
    """The private data folder a run asked for, or None on a normal launch.

    Read it wherever the app decides where settings and data live; a driver
    cannot redirect an app that never asks.
    """
    return os.environ.get(ENV_PREFIX + "_DATA_ROOT") or None


def script_path() -> "str | None":
    return os.environ.get(ENV_PREFIX + "_DRIVE")


def load_steps(path: str) -> "list | None":
    try:
        steps = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        say("drive: cannot read %s: %s" % (path, exc))
        return None
    if not isinstance(steps, list):
        say("drive: %s is not a JSON list of steps" % path)
        return None
    return steps


class DriverCore:
    """Subclass it: `_after`, `_texts`, `_buttons`, `_capture`, `_close_window`."""

    def __init__(self, app, steps, *, ledger=None, script=None) -> None:
        self._app, self._steps, self._index = app, steps, 0
        # Never None: a hand-built driver gets a ledger that listens to nothing.
        self._ledger = ledger if ledger is not None else drive_ledger.Ledger()
        self._script = script
        self._shots: "list[str]" = []
        self._run_id = drive_ledger.new_run_id()
        self._started = time.time()
        self._hold, self._hold_ms = None, 500

    # -- what a toolkit supplies --------------------------------------------

    def _after(self, ms: int, callback) -> None:
        raise NotImplementedError

    def _texts(self):
        """Every visible piece of widget text."""
        raise NotImplementedError

    def _buttons(self):
        """(label, press) for everything a `click` can reach."""
        raise NotImplementedError

    def _capture(self, path: str) -> "tuple[bool, str]":
        raise NotImplementedError

    def _close_window(self) -> None:
        raise NotImplementedError

    # -- running ------------------------------------------------------------

    def start(self) -> None:
        self._ledger.start_drive()
        atexit.register(self._finalize, "exit")   # only if there is no `quit`
        self._after(600, self._run_next)

    def _run_next(self) -> None:
        """Do a step AND arm the next. `step()` alone arms nothing, which is
        what a test stepping by hand wants (a timer leaked per step corrupted a
        whole suite once)."""
        if self._hold is not None:
            if self._hold():
                self._after(self._hold_ms, self._run_next)
                return
            self._hold, self._hold_ms = None, 500
        if not self.step():
            return
        last = self._steps[self._index - 1]
        self._after(int(last.get("after_ms", _DEFAULT_AFTER_MS)), self._run_next)

    def step(self) -> bool:
        if self._index >= len(self._steps):
            return False
        step = self._steps[self._index]
        self._index += 1
        name = str(step.get("do", ""))
        handler = getattr(self, "_do_" + name, None)
        if handler is None:
            self._ledger.step_failed(self._index, name, "unknown step")
            return True
        try:
            handler(step)
        except Exception as exc:                              # noqa: BLE001
            # A failed step is a failure OF THE RUN, not a printed remark, and
            # it must not strand the `quit` that ends the run.
            self._ledger.step_failed(self._index, name, str(exc), exc)
        return True

    # -- steps --------------------------------------------------------------

    def _do_wait(self, step) -> None:
        pass

    def _do_click(self, step) -> None:
        want = str(step.get("text", "")).strip().lower()
        for label, press in self._buttons():
            if want and want in label.lower():
                press()                       # the label was read BEFORE this
                say("drive: click -> %r" % label)
                return
        raise LookupError("no button matching %r" % want)

    def _check(self, step):
        check, text = str(step.get("check", "")), str(step.get("text", ""))
        if check == "widget_text":
            hit = next((t for t in self._texts()
                        if text and text.lower() in t.lower()), "")
            return bool(hit), hit
        if check == "diagnostic_contains":   # the LIVE ledger, never a file
            return self._ledger.contains(text), self._ledger.summary()
        raise ValueError("unknown check %r" % check)

    def _do_expect(self, step) -> None:
        """Assert state, polling: UI state settles asynchronously. Failure is
        permanent -- a later success never erases it."""
        unknown = sorted(set(step) - _EXPECT_KEYS)
        if unknown:
            raise ValueError("unknown expect key(s): %s" % ", ".join(unknown))
        ident = str(step.get("id") or step.get("check"))
        within = int(step.get("within_ms", 0))
        began = time.monotonic()

        def poll() -> bool:
            elapsed = int((time.monotonic() - began) * 1000)
            try:
                ok, actual = self._check(step)
            except Exception as exc:                          # noqa: BLE001
                self._ledger.expect(ident, False, expected=step, actual=None,
                                    elapsed_ms=elapsed, reason="check raised: %s" % exc)
                return False
            if ok:
                self._ledger.expect(ident, True, expected=step, actual=actual,
                                    elapsed_ms=elapsed)
                return False
            if elapsed >= within:
                self._ledger.expect(ident, False, expected=step, actual=actual,
                                    elapsed_ms=elapsed,
                                    reason="not satisfied within %d ms" % within)
                return False
            return True

        if poll():
            self._hold, self._hold_ms = poll, 100

    def _do_expect_clean(self, step) -> None:
        """Nothing wrong so far AND quiet for `settle_ms`. Without the window, a
        callback that throws 200 ms after this check passes it, and the run is
        still not clean."""
        settle = int(step.get("settle_ms", 1000))
        began = time.monotonic()

        def poll() -> bool:
            elapsed = int((time.monotonic() - began) * 1000)
            if self._ledger.drive_diagnostics():
                self._ledger.expect("expect_clean", False, expected="no diagnostics",
                                    actual=self._ledger.summary(), elapsed_ms=elapsed,
                                    reason=self._ledger.summary())
                return False
            if elapsed >= settle:
                self._ledger.expect("expect_clean", True, expected="no diagnostics",
                                    actual="none", elapsed_ms=elapsed)
                return False
            return True

        if poll():
            self._hold, self._hold_ms = poll, 100

    def _do_shot(self, step) -> None:
        """The window as it renders itself; it need not be on screen."""
        path = Path(str(step.get("path") or "shot.png"))
        if not path.is_absolute() and self._script:
            path = Path(self._script).parent / path
        path.parent.mkdir(parents=True, exist_ok=True)
        ok, detail = self._capture(str(path))
        if not ok:
            raise RuntimeError(detail)
        self._shots.append(str(path))
        say("drive: shot -> %s (%s)" % (path, detail))

    def _do_log_report(self, step) -> None:
        say("drive: startup -- " + self._ledger.summary(drive_ledger.STARTUP))
        say("drive: drive   -- " + self._ledger.summary(drive_ledger.DRIVE))

    # -- ending -------------------------------------------------------------

    def _finalize(self, reason: str) -> dict:
        """Uninstall hooks, snapshot, write the report ONCE, before any exit."""
        first = not self._ledger.finalized
        report = self._ledger.finalize(lambda: drive_ledger.build_report(
            self._ledger, script=self._script, run_id=self._run_id,
            started=self._started, reason=reason, shots=self._shots,
            steps_run=self._index, steps_in_script=len(self._steps)))
        if first and self._script:
            path = (os.environ.get(ENV_PREFIX + "_DRIVE_REPORT")
                    or str(Path(self._script).with_suffix(".report.json")))
            try:
                drive_ledger.write_report_atomically(path, report)
                say("drive: report -> %s" % path)
            except (OSError, ValueError, TypeError) as exc:
                say("drive: could not write %s: %s" % (path, exc))
        return report

    def _do_quit(self, step) -> None:
        code = 0 if self._finalize("quit")["passed"] else 1
        say("drive: quit (exit %d)" % code)
        if self._script:      # a hand-built driver must never exit the test runner
            timer = threading.Timer(0.2, self._exit_now, args=(code,))
            timer.daemon = True
            timer.start()
        self._close_window()

    @staticmethod
    def _exit_now(code: int) -> None:
        # os._exit skips interpreter shutdown (and flushing), and is the only way
        # to end a run a background thread would otherwise hold open.
        for stream in (sys.stdout, sys.stderr):
            if stream is None:      # a windowed build has no console streams
                continue
            try:
                stream.flush()
            except (OSError, ValueError):
                pass
        os._exit(code)
