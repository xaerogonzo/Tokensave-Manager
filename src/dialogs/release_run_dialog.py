"""release_run_dialog -- the release window for a project whose workflow builds and drafts its release.

Two clicks. **Prepare** bumps the version and changelog in a temporary checkout and drafts the
summary. **Make release** is the person's approval of that summary, and of the merge and the tag
that follow; the steps then run by themselves and the window shows where they are. The second
click, Publish, is made on GitHub. Closing the window stops the waiting, not GitHub; opening it
again offers **Continue**.
"""

from __future__ import annotations

import os
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, scrolledtext, ttk

from constants import C
from theme import UiPumpMixin
from helpers import release_bump as rb
from helpers import release_flow as rfl
from helpers import release_postcheck as rpc
from helpers import release_run as rr

_GLYPH = {"": ("○", "overlay0"), "run": ("…", "peach"), "ok": ("✔", "green"), "fail": ("✖", "red")}


class ReleaseRunDialog(UiPumpMixin, tk.Toplevel):
    def __init__(self, parent, path: str, cfg, *, env: "rfl.Env | None" = None, opener=webbrowser.open,
                 drafter=rr.draft_summary):
        super().__init__(parent)
        self.title(f"Release — {os.path.basename(os.path.normpath(path))}")
        self.geometry("720x760")
        self.minsize(620, 560)
        self.configure(bg=C["base"])
        self._path, self._cfg, self._open, self._drafter = path, cfg, opener, drafter
        self._env = env or rfl.Env.from_config(cfg)
        self._record: "rr.Record | None" = None
        self._stop = threading.Event()
        self._busy = False
        self._draft_url = ""
        self._version = tk.StringVar()
        self._build()
        self._start_ui_pump()
        self.bind("<Destroy>", lambda e: self._stop.set() if e.widget is self else None)
        self._load()

    # ── layout ───────────────────────────────────────────────────────────

    def _label(self, parent, text="", colour="text", **kw) -> tk.Label:
        kw.setdefault("font", ("Segoe UI", 9))
        return tk.Label(parent, text=text, bg=C["base"], fg=C[colour], justify=tk.LEFT, anchor=tk.W,
                        wraplength=660, **kw)

    def _build(self) -> None:
        top = tk.Frame(self, bg=C["base"])
        top.pack(fill=tk.X, padx=20, pady=(16, 6))
        self._label(top, "Version").pack(side=tk.LEFT)
        tk.Entry(top, textvariable=self._version, width=12, font=("Segoe UI", 10), bg=C["surface0"], fg=C["text"],
                 insertbackground=C["text"], relief=tk.FLAT).pack(side=tk.LEFT, padx=8, ipady=3)
        self._prepare_btn = ttk.Button(top, text="Prepare", command=self._prepare)
        self._prepare_btn.pack(side=tk.LEFT)
        self._current = self._label(top, "", "overlay0")
        self._current.pack(side=tk.LEFT, padx=10)

        self._status = self._label(self, "", "subtext")
        self._status.pack(fill=tk.X, padx=20)

        # Everything under the text box is packed from the bottom first, so a long checklist
        # shrinks the box instead of falling off the window.
        self._checklist = self._label(self, "", "overlay0")
        self._checklist.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=(8, 14))
        steps = tk.Frame(self, bg=C["base"])
        steps.pack(side=tk.BOTTOM, fill=tk.X, padx=20)
        self._rows: "dict[str, tuple[tk.Label, tk.Label]]" = {}
        for step, label in rr.STEPS:
            line = tk.Frame(steps, bg=C["base"])
            line.pack(fill=tk.X)
            glyph = self._label(line, "○", "overlay0", width=2)
            glyph.pack(side=tk.LEFT, anchor=tk.N)
            text = self._label(line, label)
            text.pack(side=tk.LEFT, fill=tk.X)
            self._rows[step] = (glyph, text)

        row = tk.Frame(self, bg=C["base"])
        row.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=8)
        self._go_btn = ttk.Button(row, text="Make release", command=self._approve, state=tk.DISABLED)
        self._go_btn.pack(side=tk.LEFT)
        self._open_btn = ttk.Button(row, text="Open the draft on GitHub", command=self._open_draft, state=tk.DISABLED)
        self._open_btn.pack(side=tk.RIGHT)

        self._label(self, "Release page text (edit it, then press Make release)").pack(fill=tk.X, padx=20, pady=(8, 2))
        self._summary = scrolledtext.ScrolledText(self, height=10, wrap=tk.WORD, font=("Segoe UI", 9),
                                                  bg=C["surface0"], fg=C["text"], insertbackground=C["text"])
        self._summary.pack(fill=tk.BOTH, expand=True, padx=20)

    # ── state ────────────────────────────────────────────────────────────

    def _say(self, text: str, colour: str = "subtext") -> None:
        self._status.configure(text=text, fg=C[colour])

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._prepare_btn.configure(state=tk.DISABLED if busy else tk.NORMAL)
        if busy:
            self._go_btn.configure(state=tk.DISABLED)

    def _work(self, job, done) -> None:
        """Run `job` off the Tk thread, hand its result or error to `done` on it."""
        def run():
            try:
                result, error = job(), ""
            except rr.Stopped:
                return
            except Exception as exc:  # noqa: BLE001 -- shown to the person, never swallowed
                result, error = None, str(exc) or type(exc).__name__
            self._post(done, result, error)
        self._set_busy(True)
        threading.Thread(target=run, daemon=True).start()

    def _load(self) -> None:
        def job():
            record = rr.load_record(self._env, self._path)
            return record, rr.last_release(self._env, self._path)

        def done(result, error):
            self._set_busy(False)
            if error:
                self._say(error, "red")
                return
            record, last = result
            self._current.configure(text=f"last release: v{last}" if last else "no release yet")
            self._version.set(rb.next_version(last) if last else "1.0.0")
            if record and record.approved and not record.done:
                self._record = record
                self._version.set(record.version)
                self._put_summary(record.summary)
                self._go_btn.configure(text=f"Continue {record.tag}", state=tk.NORMAL)
                self._say(f"{record.tag} was approved and is not finished. Continue picks up where it stopped.", "peach")
            else:
                self._say("Pick the version, then Prepare. Your own folder and branch are not touched.")

        self._work(job, done)

    def _put_summary(self, text: str) -> None:
        self._summary.delete("1.0", tk.END)
        self._summary.insert("1.0", text)

    # ── prepare ──────────────────────────────────────────────────────────

    def _prepare(self) -> None:
        version = self._version.get().strip().lstrip("v")
        old = self._record
        if old and old.approved and not old.done and not messagebox.askyesno(
                "Start over?", f"{old.tag} is part-way through. Start over?\n\nAnything already on GitHub "
                "(a pull request or tag) stays there.", parent=self):
            return
        self._record = None
        self._go_btn.configure(text="Make release")
        self._put_summary("")

        def job():
            prepared = rr.prepare(self._env, self._path, version,
                                  say=lambda m: self._post(self._say, m))
            self._post(self._say, "Drafting the summary…")
            return prepared, self._drafter(self._cfg, version, prepared.entries)

        def done(result, error):
            self._set_busy(False)
            if error:
                self._say(error, "red")
                return
            prepared, (summary, note) = result
            self._record = prepared.record
            self._put_summary(summary)
            self._go_btn.configure(state=tk.NORMAL)
            self._say(f"Ready. Version changed in: {', '.join(prepared.changed) or 'nothing (already bumped)'}. {note}")

        self._work(job, done)

    # ── release ──────────────────────────────────────────────────────────

    def _approve(self) -> None:
        record = self._record
        if not record or self._busy:
            return
        summary = self._summary.get("1.0", tk.END).strip()
        if not record.approved:
            if not summary:
                self._say("Write the release page text first.", "red")
                return
            if not messagebox.askyesno(
                    "Make release",
                    f"Make {record.tag}?\n\nThis opens a pull request, merges it into {record.base} when its "
                    f"checks pass, and pushes the tag {record.tag}, which starts the build.\n\n"
                    "Nothing is published: you press Publish on GitHub.", parent=self):
                return
        env, path, stop = self._env, self._path, self._stop

        def job():
            rr.approve(env, path, record, summary)
            shipper = rr.Shipper(env, path, record,
                                 lambda *a: self._post(self._report, *a), stop=stop)
            shipper.run()
            cfg = rfl.load_config(path)[0]
            return shipper.draft_url, rpc.load_checklist(path, cfg)[0]

        def done(result, error):
            self._set_busy(False)
            if error:
                label = f"Continue {record.tag}" if record.approved else "Make release"
                self._go_btn.configure(text=label, state=tk.NORMAL)
                self._say(error, "red")
                return
            self._draft_url, items = result
            self._open_btn.configure(state=tk.NORMAL if self._draft_url else tk.DISABLED)
            self._say(f"✔ {record.tag} is drafted. Try the installer, then press Publish on GitHub.", "green")
            self._checklist.configure(text="Try by hand:\n" + "\n".join(f"• {i}" for i in items))

        self._say(f"Making {record.tag}. You can close this window and Continue later.", "peach")
        self._work(job, done)

    def _report(self, step: str, state: str, text: str) -> None:
        glyph, colour = _GLYPH[state]
        mark, line = self._rows[step]
        label = dict(rr.STEPS)[step]
        mark.configure(text=glyph, fg=C[colour])
        line.configure(text=f"{label}: {text}" if text else label)

    def _open_draft(self) -> None:
        if self._draft_url:
            self._open(self._draft_url)
