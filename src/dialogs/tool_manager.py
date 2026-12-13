"""ToolManagerDialog — unified install/update/uninstall lifecycle for the
code-graph tools (v4.8).

Opened from Settings → tokensave or CodeGraph section ('🛠️ Open Tool
Manager…' shortcuts) OR from the Help tab header ('💾 Tool Manager…').

Per-tool row layout:
  * Binary status (path + version + latest-available comparison)
  * MCP wiring status
  * Three action buttons: Install / Update / Uninstall

Cascading uninstall (G-D non-fatal at MCP step):
  1. MCP cleanup via the tool's own ``uninstall`` subcommand.
     Failure → log warning, CONTINUE.
  2. Binary removal (npm uninstall for codegraph; shutil.rmtree of the
     manager-owned dir for tokensave-when-manager-installed).
     Failure → log error and bail.
  3. Always clear ``cfg.raw[<tool>_exe]`` + ``cfg.save()`` (G-F).
  4. Refresh row state.

Concurrency (G-G): every action handler synchronously calls
``_set_row_busy(tool_id, True)`` BEFORE spawning the worker thread, and
the worker's ``finally`` always restores button state by posting through
``UiPumpMixin._post`` — never by touching Tk from the worker itself.

Discovery surfaces:
  * Settings → tokensave section: '🛠️ Open Tool Manager…' button
  * Settings → CodeGraph section: '🛠️ Open Tool Manager…' button
  * Help tab header: '💾 Tool Manager…' button
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from constants import C, CREATE_NO_WINDOW
from helpers.detection import _detect_codegraph, _detect_npm
from helpers.install_codegraph import (
    codegraph_version,
    detect_codegraph_after_install,
    install_codegraph,
    uninstall_codegraph,
    update_codegraph,
)
from helpers.install_tokensave import (
    install_tokensave_via_download,
    is_manager_installed,
    manager_install_dir,
    releases_human_url,
)
from helpers.mcp import _claude_code_mcp_has_codegraph
from theme import UiPumpMixin, _Tooltip

if TYPE_CHECKING:
    from state import ManagerConfig


_TOKENSAVE_VERSION_RE = re.compile(r"(\d+\.\d+\.\d+(?:\.\d+)?)")

# Every action-button key a row MAY have. wire_btn / refresh_btn /
# servers_btn are tokensave-only, daemons_btn is codegraph-only — callers
# iterate this and check membership rather than indexing blindly.
# Anything listed here MUST also have an entry in _BTN_DEFAULT_TEXT:
# _set_row_busy restores labels by indexing that dict directly.
_BTN_KEYS: tuple = (
    "install_btn", "update_btn", "uninstall_btn", "wire_btn", "refresh_btn",
    "servers_btn", "daemons_btn", "locate_btn",
)

def _elide(text: str, limit: int = 48) -> str:
    """Middle-elide so both ends survive. Paths are unreadable head-truncated.

    Bounding this is not cosmetic. A Tk label with no width and no wraplength
    requests its full natural width, and one long path took the whole row's
    requested width to 785 inside a 720-wide dialog — which clips the
    right-most button, the exact failure this file already records once.
    """
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    keep = (limit - 1) // 2
    return text[:keep] + "…" + text[-keep:]


def _analyzer_state(spec, cfg) -> tuple:
    """`(availability, exe)` for one analyzer row, honouring its config key.

    A thin seam over `headless_analyzers.resolve` so the dialog never decides
    for itself where a tool lives — the table owns probe order, and a second
    opinion here is how the two drift apart.
    """
    from helpers.headless_analyzers import resolve
    raw = cfg.raw if isinstance(cfg.raw, dict) else {}
    return resolve(spec, raw.get(spec.config_key, ""))


def _manager_label(installers, spec) -> str:
    manager = installers.manager_for(spec)
    return manager.label if manager else "this installer"


_BTN_DEFAULT_TEXT: dict = {
    "install_btn":   "Install",
    "update_btn":    "Update",
    "uninstall_btn": "Uninstall",
    "locate_btn":    "Locate…",
    "wire_btn":      "🔌  Wire into agents…",
    "refresh_btn":   "♻  Refresh agent config",
    "servers_btn":   "🔌  Manage servers…",
    "daemons_btn":   "🔌  Manage daemons…",
}


def _tokensave_version(exe: str) -> str:
    """Quick `tokensave --version` probe; '' on any error."""
    if not exe or not os.path.isfile(exe):
        return ""
    try:
        r = subprocess.run(
            [exe, "--version"],
            capture_output=True, text=True, timeout=5,
            creationflags=CREATE_NO_WINDOW,
            encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if r.returncode != 0:
        return ""
    m = _TOKENSAVE_VERSION_RE.search((r.stdout or "").strip())
    return m.group(1) if m else ""


def _persist_cfg_clear(cfg, key: str) -> None:
    """Clear a cfg key and save — used by both uninstall paths (G-F).

    Wrapping the clear+save pair in a single helper makes the discipline
    visible at every callsite: cfg.raw[key] = "" PLUS cfg.save() is
    the contract, not just the mutation.
    """
    try:
        cfg.raw[key] = ""
        cfg.save()
    except Exception:
        pass


class ToolManagerDialog(UiPumpMixin, tk.Toplevel):
    """Install / Update / Uninstall lifecycle dialog for tokensave + codegraph."""

    def __init__(self, parent, cfg: "ManagerConfig") -> None:
        super().__init__(parent)
        self._parent = parent
        self._cfg = cfg
        self.title("💾 Tool Manager — TokenSave Manager")
        self.configure(bg=C["base"])
        self.resizable(True, True)
        # Three rows, a log pane and a sticky footer. Sized for the
        # content: at the old 540 the third row was laid out with no
        # vertical room left and rendered as an empty titled box — its
        # children never mapped, which is also why the geometry oracle
        # could not see it (it skips unmapped widgets, since a widget
        # can be legitimately hidden).
        # A provisional floor only. The real one is set in _centre_on_parent
        # from the content's own requested height, because that number differs
        # per platform -- 872 on Windows, 912 on the Linux CI runner -- and any
        # constant written here is measured on whichever machine wrote it.
        self.minsize(640, 640)
        self.grab_set()

        # Per-tool widget bookkeeping (populated by _build_tool_row).
        self._tool_widgets: dict = {}
        # G-G concurrency: True while a worker is running for this tool.
        self._row_busy: dict = {"tokensave": False, "codegraph": False,
                                "pyscope": False}
        # Analyzers keep their own bookkeeping. See _build_analyzers_section on
        # why they are not folded into _tool_widgets / _row_busy.
        self._analyzer_widgets: dict = {}
        self._analyzer_busy: dict = {}

        self._build_header()
        self._build_action_bar()       # bottom, packed first
        self._build_log_pane()         # also packed bottom
        self._build_tool_row("tokensave", "tokensave",
                             "Code-graph indexer (per-project)")
        ttk.Separator(self, orient="horizontal").pack(
            fill=tk.X, padx=18, pady=(8, 8))
        self._build_tool_row("codegraph", "CodeGraph",
                             "Alternative code-graph tool")
        ttk.Separator(self, orient="horizontal").pack(
            fill=tk.X, padx=18, pady=(8, 8))
        # Status-only. PyScope is a uv tool over a local editable checkout
        # rather than a package this manager can fetch, so there is no
        # Install / Update / Uninstall to offer. The row says so rather than
        # rendering three dead buttons, which would read as a broken feature
        # instead of an absent one.
        self._build_tool_row("pyscope", "PyScope",
                             "Code comprehension — how much is established",
                             actions=False)
        ttk.Separator(self, orient="horizontal").pack(
            fill=tk.X, padx=18, pady=(8, 8))
        self._build_analyzers_section()

        # Workers post to _ui_queue; nothing runs it until this starts.
        self._start_ui_pump()

        self._refresh_state()
        self._centre_on_parent(parent)

    # ── Section builders ──────────────────────────────────────────────────────

    def _build_header(self) -> None:
        hdr = tk.Frame(self, bg=C["surface0"], padx=14, pady=10)
        hdr.pack(fill=tk.X)
        tk.Label(
            hdr, text="💾  Tool Manager",
            bg=C["surface0"], fg=C["blue"],
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor=tk.W)
        tk.Label(
            hdr,
            text=("Install, update, or uninstall the code-graph tools "
                  "from one place. Each tool has its own row below with "
                  "current version + MCP-wiring status + the three "
                  "lifecycle actions. Uninstall is cascading — it strips "
                  "MCP wiring first, then removes the binary.\n\n"
                  "PyScope is status-only: it is a uv tool over a local "
                  "checkout rather than a package this manager can fetch, "
                  "so the row reports where it is and whether it answers, "
                  "and Locate… is the only action it offers."),
            bg=C["surface0"], fg=C["text"], font=("Segoe UI", 9),
            wraplength=600, justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(4, 0))

    def _build_action_bar(self) -> None:
        """Close button — packed BOTTOM before the rest (sticky-footer)."""
        ttk.Separator(self, orient="horizontal").pack(
            fill=tk.X, side=tk.BOTTOM)
        bar = tk.Frame(self, bg=C["base"], padx=18, pady=10)
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        ttk.Button(bar, text="Close",
                   command=self.destroy).pack(side=tk.RIGHT)

    def _build_log_pane(self) -> None:
        wrap = tk.LabelFrame(
            self, text="Output",
            fg=C["overlay0"], bg=C["base"],
            font=("Segoe UI", 8, "bold"),
        )
        wrap.pack(fill=tk.X, side=tk.BOTTOM, padx=18, pady=(4, 4))
        self._log_txt = tk.Text(
            wrap, height=6, font=("Consolas", 8),
            bg=C["mantle"], fg=C["text"],
            relief=tk.FLAT, padx=6, pady=4,
            wrap=tk.NONE, state=tk.DISABLED,
        )
        self._log_txt.pack(fill=tk.X, padx=8, pady=(6, 8))

    def _build_tool_row(self, tool_id: str, label: str, subtitle: str,
                        actions: bool = True) -> None:
        """One tool's status block, and its lifecycle buttons when it has any.

        ``actions=False`` builds a status-only row. A tool this manager cannot
        install has no Install / Update / Uninstall to disable, and offering
        them greyed out would claim the feature exists but is unavailable when
        in fact it was never the manager's job.
        """
        wrap = tk.LabelFrame(
            self, text=f"{label}  —  {subtitle}",
            fg=C["subtext"], bg=C["base"],
            font=("Segoe UI", 9, "bold"),
        )
        wrap.pack(fill=tk.X, padx=18, pady=(8, 0))

        # Status rows (binary + MCP)
        bin_lbl = tk.Label(
            wrap, text="(checking…)",
            bg=C["base"], fg=C["text"],
            font=("Consolas", 9), anchor=tk.W, justify=tk.LEFT,
            wraplength=580,
        )
        bin_lbl.pack(anchor=tk.W, padx=12, pady=(6, 0))
        mcp_lbl = tk.Label(
            wrap, text="(checking…)",
            bg=C["base"], fg=C["text"],
            font=("Consolas", 9), anchor=tk.W, justify=tk.LEFT,
            wraplength=580,
        )
        mcp_lbl.pack(anchor=tk.W, padx=12, pady=(0, 4))

        # Action button row
        btn_row = tk.Frame(wrap, bg=C["base"])
        btn_row.pack(fill=tk.X, padx=12, pady=(2, 4))

        if not actions:
            locate_btn = ttk.Button(
                btn_row, text="Locate…",
                command=lambda t=tool_id: self._on_locate(t))
            locate_btn.pack(side=tk.LEFT, padx=(0, 6))
            tk.Label(
                btn_row,
                text="Not installed or updated from here — see Settings.",
                bg=C["base"], fg=C["overlay0"], font=("Segoe UI", 8),
            ).pack(side=tk.LEFT, padx=(4, 0))
            self._tool_widgets[tool_id] = {
                "wrap": wrap, "bin_lbl": bin_lbl, "mcp_lbl": mcp_lbl,
                "locate_btn": locate_btn,
            }
            return

        install_btn = ttk.Button(
            btn_row, text="Install",
            command=lambda t=tool_id: self._on_install(t))
        install_btn.pack(side=tk.LEFT, padx=(0, 6))
        update_btn = ttk.Button(
            btn_row, text="Update",
            command=lambda t=tool_id: self._on_update(t))
        update_btn.pack(side=tk.LEFT, padx=(0, 6))
        uninstall_btn = ttk.Button(
            btn_row, text="Uninstall",
            command=lambda t=tool_id: self._on_uninstall(t))
        uninstall_btn.pack(side=tk.LEFT, padx=(0, 6))

        self._tool_widgets[tool_id] = {
            "wrap":         wrap,
            "bin_lbl":      bin_lbl,
            "mcp_lbl":      mcp_lbl,
            "install_btn":  install_btn,
            "update_btn":   update_btn,
            "uninstall_btn": uninstall_btn,
        }

        # Per-tool extra buttons — agent wiring is tokensave-only, daemon
        # management is codegraph-only. This makes _tool_widgets hold
        # DIFFERENT keys per row, so every loop over button keys must
        # tolerate absence (see _set_row_busy / _apply_row_state / _row_buttons).
        #
        # They get their OWN row. Packed beside the three lifecycle buttons
        # they overflowed a 720px dialog and the LAST one was squeezed to a
        # single pixel: "Manage servers…" was in the widget tree and
        # invisible to the user for its entire life. That is worse than a
        # missing button, because the code around it reads as though the
        # feature is available — and it is the one control someone reaches
        # for when a stale `tokensave serve` is holding a database lock,
        # which is why _apply_row_state deliberately leaves it enabled even
        # when the binary is gone.
        #
        # A second row rather than a wider dialog: widening buys exactly one
        # more button, and the next tool to gain an extra pushes a seventh
        # off the same edge.
        extra_row = tk.Frame(wrap, bg=C["base"])
        if tool_id == "tokensave":
            extra_row.pack(fill=tk.X, padx=12, pady=(0, 8))
            wire_btn = ttk.Button(
                extra_row, text="🔌  Wire into agents…",
                command=self._on_wire_agents)
            wire_btn.pack(side=tk.LEFT, padx=(0, 6))
            refresh_btn = ttk.Button(
                extra_row, text="♻  Refresh agent config",
                command=self._on_refresh_agents)
            refresh_btn.pack(side=tk.LEFT, padx=(0, 6))
            servers_btn = ttk.Button(
                extra_row, text="🔌  Manage servers…",
                command=self._on_manage_tokensave_servers)
            servers_btn.pack(side=tk.LEFT, padx=(0, 6))
            self._tool_widgets[tool_id]["wire_btn"] = wire_btn
            self._tool_widgets[tool_id]["refresh_btn"] = refresh_btn
            self._tool_widgets[tool_id]["servers_btn"] = servers_btn
        elif tool_id == "codegraph":
            extra_row.pack(fill=tk.X, padx=12, pady=(0, 8))
            daemons_btn = ttk.Button(
                extra_row, text="🔌  Manage daemons…",
                command=self._on_manage_codegraph_daemons)
            daemons_btn.pack(side=tk.LEFT, padx=(0, 6))
            self._tool_widgets[tool_id]["daemons_btn"] = daemons_btn

    # ── Analyzers ─────────────────────────────────────────────────────────────
    #
    # A COMPACT section rather than three more `_build_tool_row` calls, and the
    # reason was measured rather than guessed: the dialog declares 720x830 and
    # already requires 746, so there were 84 pixels of slack. Three LabelFrame
    # rows at ~130 each would have overflowed it — which is exactly the failure
    # this file already documents once, where "Manage servers…" sat in the
    # widget tree at one pixel wide and invisible for its entire life.
    #
    # It is also deliberately NOT wired into `_tool_widgets` / `_row_busy` /
    # `_apply_row_state`. Those are keyed to the three tools that have a binary
    # and an MCP presence; an analyzer has neither, and bending them would give
    # every analyzer a meaningless second status line and push a three-tool
    # invariant out to six.

    def _build_analyzers_section(self) -> None:
        """One row per analyzer: name, state, and the actions it actually has."""
        from helpers.headless_analyzers import ANALYZERS

        wrap = tk.LabelFrame(
            self,
            text="Analyzers  —  optional; used by Run checks and `analyze`",
            fg=C["subtext"], bg=C["base"], font=("Segoe UI", 9, "bold"))
        wrap.pack(fill=tk.X, padx=18, pady=(8, 0))

        for spec in ANALYZERS:
            row = tk.Frame(wrap, bg=C["base"])
            row.pack(fill=tk.X, padx=12, pady=1)

            tk.Label(row, text=spec.label, width=13, anchor=tk.W,
                     bg=C["base"], fg=C["text"], font=("Consolas", 9)
                     ).pack(side=tk.LEFT)

            # Buttons first, packed right, so the status label takes whatever
            # is left instead of pushing the last button off the edge.
            locate_btn = ttk.Button(
                row, text="Locate…",
                command=lambda k=spec.key: self._on_analyzer_locate(k))
            locate_btn.pack(side=tk.RIGHT, padx=(4, 0))
            remove_btn = ttk.Button(
                row, text="Remove",
                command=lambda k=spec.key: self._on_analyzer_action(
                    k, "uninstall"))
            remove_btn.pack(side=tk.RIGHT, padx=(4, 0))
            primary_btn = ttk.Button(
                row, text="Install",
                command=lambda k=spec.key: self._on_analyzer_primary(k))
            primary_btn.pack(side=tk.RIGHT, padx=(4, 0))

            # `width` in characters bounds what the label REQUESTS; `expand`
            # below is what it actually gets. Deliberately small, and the
            # number was measured rather than chosen:
            #
            #   everything else in the row   337px
            #   budget at the dialog minimum 580px   (minsize 640 less padding)
            #   width=50 -> label 306px -> row 643px   over by 63
            #   width=24 -> label 150px -> row 487px   93px of slack
            #
            # An unbounded label requests its full natural width, and one long
            # path took this row to 785px inside a 720px dialog. But bounding
            # it at what merely fits the OPENING width is not enough either:
            # the guard in tests measures against `minsize`, because that is
            # the smallest the user can drag the dialog to, and a row that only
            # fits when the window is large clips the last button when it is
            # not. The slack is deliberate headroom for platforms whose fonts
            # are wider than this one's.
            status_lbl = tk.Label(
                row, text="(checking…)", anchor=tk.W, justify=tk.LEFT,
                width=24, bg=C["base"], fg=C["overlay0"],
                font=("Consolas", 8))
            status_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
            # The elided text loses the middle of a path; the tooltip is where
            # the whole thing stays available.
            tip = _Tooltip(status_lbl, "")

            self._analyzer_widgets[spec.key] = {
                "status": status_lbl, "primary": primary_btn,
                "remove": remove_btn, "locate": locate_btn, "tip": tip,
            }
            self._analyzer_busy[spec.key] = False

    def _refresh_analyzers(self) -> None:
        """Re-read every analyzer row. Cheap: `which` plus an `isfile`."""
        from helpers import install_analyzers as installers
        from helpers.headless_analyzers import BY_KEY, MISSING, READY

        for key, widgets in self._analyzer_widgets.items():
            spec = BY_KEY[key]
            state, exe = _analyzer_state(spec, self._cfg)
            can_install, detail = installers.availability(spec)
            busy = self._analyzer_busy[key]
            ours = installers.managed_binary(spec)
            foreign = bool(exe) and not installers.managed_here(spec, exe)

            if state == READY:
                text, colour = "ready · %s" % exe, C["green"]
                if can_install != "ok":
                    # Update and Remove are about to be greyed out. A disabled
                    # button with no stated reason is the "red row with no
                    # explanation" failure one dialog over, so say why here
                    # rather than leaving the user to guess.
                    manager = installers.manager_for(spec)
                    text += ("  ·  update/remove need %s"
                             % (manager.label if manager else "an install route"))
                elif foreign and ours:
                    text += ("  ·  %s copy at %s"
                             % (_manager_label(installers, spec), ours))
                elif foreign:
                    text += ("  ·  not a %s install — Install adds one"
                             % _manager_label(installers, spec))
            elif state == MISSING:
                # A configured path that is not there. Distinct from absence,
                # and the one state here that is genuinely an error.
                text, colour = ("configured, executable missing · %s" % exe,
                                C["red"])
            elif can_install == "ok":
                text, colour = ("not installed · %s"
                                % installers.command_hint(spec), C["overlay0"])
            else:
                # Cannot be installed from here. Say what to do instead of
                # offering a button that can only fail — the posture
                # `settings_pyscope` takes for the same reason.
                text, colour = "not installed · %s" % detail, C["peach"]

            widgets["status"].configure(text=_elide(text), fg=colour)
            # The full, un-elided text lives here so nothing is actually lost.
            # `_text` is the attribute _Tooltip._show actually reads. Setting a
            # `text` attribute instead succeeds silently and leaves every
            # tooltip blank — which is why this is not wrapped in a try/except
            # that would hide exactly that.
            widgets["tip"]._text = text
            widgets["primary"].configure(
                text="Update" if ours else "Install",
                state=(tk.NORMAL if can_install == "ok" and not busy
                       else tk.DISABLED))
            widgets["remove"].configure(
                state=(tk.NORMAL if ours and can_install == "ok"
                       and not busy else tk.DISABLED))
            # Always live: pointing at a binary is how a row reporting "not
            # installed" gets corrected, so gating it on `installed` would
            # disable it exactly when it is needed. Same rule as `locate_btn`
            # on the PyScope row.
            widgets["locate"].configure(
                state=tk.DISABLED if busy else tk.NORMAL)

    def _on_analyzer_primary(self, key: str) -> None:
        """Install when we have no managed copy, update when we do.

        A conda ruff on PATH is ready for analysis and still not ours.
        Install adds a uv/npm copy beside it; Update upgrades that copy.
        """
        from helpers import install_analyzers as installers
        from helpers.headless_analyzers import BY_KEY
        spec = BY_KEY[key]
        ours = installers.managed_binary(spec)
        self._on_analyzer_action(key, "update" if ours else "install")

    def _on_analyzer_action(self, key: str, verb: str) -> None:
        """Run one package-manager verb on a worker thread.

        Busy is set **synchronously before** the thread starts, the same G-G
        discipline `_set_row_busy` follows: otherwise a double-click spawns two
        installs of the same package.
        """
        from helpers import install_analyzers as installers
        from helpers.headless_analyzers import BY_KEY

        if self._analyzer_busy.get(key):
            return
        spec = BY_KEY[key]
        _state, exe = _analyzer_state(spec, self._cfg)
        ours = installers.managed_binary(spec)
        self._analyzer_busy[key] = True
        self._refresh_analyzers()
        self._log("%s: %s…" % (spec.label, verb))

        def worker() -> None:
            ok = False
            try:
                kwargs = {"on_log": self._log_threadsafe}
                if verb in ("update", "uninstall"):
                    # The resolved exe can be conda's. Pass the copy we own
                    # so refuse does not fire, and conda is never uninstalled.
                    kwargs["exe"] = ours or exe
                ok, log = getattr(installers, verb)(spec, **kwargs)
                self._post(self._log, "%s: %s %s" % (
                    spec.label, verb, "succeeded" if ok else "FAILED"))
                if not ok:
                    # The tail carries the reason; the full log is above.
                    self._post(self._log, log.strip().splitlines()[-1]
                               if log.strip() else "(no output)")
            except Exception as exc:                     # noqa: BLE001
                message = str(exc)
                self._post(self._log, "%s: %s errored: %s"
                           % (spec.label, verb, message))
            finally:
                # Always, on success or failure: a row stuck busy is a row
                # whose buttons never come back.
                self._post(self._finish_analyzer, key, verb, ok)

        threading.Thread(target=worker, daemon=True,
                         name="analyzer-%s" % key).start()

    def _finish_analyzer(self, key: str, verb: str = "",
                         ok: bool = False) -> None:
        from helpers import install_analyzers as installers
        from helpers.headless_analyzers import BY_KEY

        spec = BY_KEY[key]
        if ok and verb == "install":
            ours = installers.managed_binary(spec)
            if ours:
                try:
                    self._cfg.raw[spec.config_key] = ours
                    self._cfg.save()
                except Exception:
                    pass
        if ok and verb == "uninstall":
            current = (self._cfg.raw or {}).get(spec.config_key, "")
            if current and installers.managed_here(spec, current):
                _persist_cfg_clear(self._cfg, spec.config_key)
        self._analyzer_busy[key] = False
        self._refresh_analyzers()

    def _on_analyzer_locate(self, key: str) -> None:
        """Point a row at a binary and persist it to that analyzer's config key.

        The keys (`ruff_exe` and friends) are read by
        `helpers/headless_analyzers`, and without this they would be reachable
        only by hand-editing JSON — a config key with no UI is a dead key.
        """
        from helpers.headless_analyzers import BY_KEY
        spec = BY_KEY[key]
        path = filedialog.askopenfilename(
            title="Select the %s executable" % spec.label,
            filetypes=[("Executable", "*.exe;*.cmd;*.bat"), ("All", "*.*")],
            parent=self)
        if not path:
            return
        self._cfg.raw[spec.config_key] = path
        self._cfg.save()
        self._log("%s: located at %s" % (spec.label, path))
        self._refresh_analyzers()

    def _centre_on_parent(self, parent) -> None:
        self.update_idletasks()
        # Both the floor and the opening height come from what the content
        # actually asks for, rather than a pixel constant.
        #
        # Every hard-coded number here has been wrong at least once: 540
        # clipped the third row into an empty titled box, 830 was too short
        # once the analyzers section arrived, and 880 — measured on Windows,
        # where the content requests 872 — clipped the last row on the Linux CI
        # runner, which requests **912** for the same widgets. Font metrics
        # differ per platform, so a constant measured on one developer's
        # machine is a guess everywhere else.
        #
        # Asking the widget removes the guess. `tests/test_dialog_tool_manager`
        # asserts `minsize >= reqheight` as an invariant, and this is what
        # keeps that true on a platform nobody has run it on yet.
        required = self.winfo_reqheight()
        self.minsize(640, required)
        w, h = 720, max(830, required)
        try:
            px = parent.winfo_x() + (parent.winfo_width()  - w) // 2
            py = parent.winfo_y() + (parent.winfo_height() - h) // 2
            self.geometry(f"{w}x{h}+{max(0, px)}+{max(0, py)}")
        except tk.TclError:
            self.geometry(f"{w}x{h}")

    # ── State refresh ─────────────────────────────────────────────────────────

    def _refresh_state(self) -> None:
        """Single source of truth: read current binary + MCP state, update
        each row's labels + button enablement."""
        # Analyzers first and unconditionally: they share nothing with the
        # three rows below, so a failure there must not leave them at
        # "(checking…)" forever.
        self._refresh_analyzers()
        # ── tokensave ─────────────────────────────────────────────────────
        ts_exe = self._cfg.tokensave_exe
        ts_installed = bool(ts_exe and os.path.isfile(ts_exe))
        if ts_installed:
            ver = _tokensave_version(ts_exe) or "(version unknown)"
            mgmt = "manager-managed" if is_manager_installed(ts_exe) else "external"
            ts_bin_text = f"✓  v{ver} at {ts_exe}  ({mgmt})"
            ts_bin_fg = C["green"]
        else:
            ts_bin_text = "✗  not installed"
            ts_bin_fg = C["red"]
        # tokensave MCP status: easier to summarise via the same Claude
        # Code config — we already classify tokensave entries via
        # helpers/mcp.py's existing tokensave classifier surface, but
        # for this dialog a simple presence check is sufficient and
        # avoids reaching into the classifier's tokensave-wrapper
        # validation machinery.
        ts_mcp_wired = self._tokensave_mcp_wired()
        ts_mcp_text = (
            "✓  MCP wired for Claude Code"
            if ts_mcp_wired else
            "✗  MCP not wired for Claude Code"
        )
        ts_mcp_fg = C["green"] if ts_mcp_wired else C["overlay0"]
        self._apply_row_state(
            "tokensave", ts_installed,
            ts_bin_text, ts_bin_fg, ts_mcp_text, ts_mcp_fg)

        # ── codegraph ─────────────────────────────────────────────────────
        cg_exe = self._cfg.codegraph_exe or _detect_codegraph()
        cg_installed = bool(cg_exe and os.path.isfile(cg_exe))
        if cg_installed:
            ver = codegraph_version(cg_exe) or "(version unknown)"
            cg_bin_text = f"✓  v{ver} at {cg_exe}"
            cg_bin_fg = C["green"]
        else:
            cg_bin_text = "✗  not installed"
            cg_bin_fg = C["red"]
        cg_mcp_wired, cg_key = _claude_code_mcp_has_codegraph()
        cg_mcp_text = (
            f"✓  MCP wired for Claude Code (mcpServers.{cg_key})"
            if cg_mcp_wired else
            "✗  MCP not wired for Claude Code"
        )
        cg_mcp_fg = C["green"] if cg_mcp_wired else C["overlay0"]
        self._apply_row_state(
            "codegraph", cg_installed,
            cg_bin_text, cg_bin_fg, cg_mcp_text, cg_mcp_fg)

        # ── pyscope ─────────────────────────────────────────────
        # Probed through helpers/pyscope.status rather than a bare version
        # call, because this row reports three answers the other two collapse
        # into one: a configured path, a launchable file, and a binary that
        # answers. "Installed" would hide the middle state entirely, and the
        # middle state is the one someone opens this dialog to diagnose.
        #
        # Bounded at TIMEOUT_DIALOG_PROBE for the same reason codegraph_version
        # bounds itself at 5s: this refresh runs synchronously, so a hung
        # binary here freezes the window.
        from helpers.pyscope import status as _pyscope_status, TIMEOUT_DIALOG_PROBE
        from helpers.pyscope import STATE_OK, STATE_ABSENT
        ps_exe = self._cfg.pyscope_exe
        ps_state = _pyscope_status(ps_exe, timeout=TIMEOUT_DIALOG_PROBE)
        ps_installed = ps_state.executable
        if ps_state.state == STATE_OK:
            ps_bin_text = f"✓  v{ps_state.version} at {ps_state.configured}"
            ps_bin_fg = C["green"]
        elif ps_state.state == STATE_ABSENT:
            ps_bin_text = "✗  not installed"
            ps_bin_fg = C["red"]
        else:
            # Launchable but not answering. Yellow, never red: this row exists
            # to keep "absent" and "broken" apart, and colouring them the same
            # undoes that at a glance.
            ps_bin_text = (f"⚠  {ps_state.configured}\n"
                           f"   {ps_state.state} — {ps_state.detail}")
            ps_bin_fg = C["yellow"]
        self._apply_row_state(
            "pyscope", ps_installed,
            ps_bin_text, ps_bin_fg,
            self._pyscope_second_line(ps_state), C["overlay0"])

    @staticmethod
    def _pyscope_second_line(ps_state) -> str:
        """What the row can honestly say beyond the binary's own state.

        Deliberately not an MCP-wiring verdict yet. The Manager does not write
        PyScope's MCP entry, so rendering a wiring line here would be a claim
        about something nothing in this build has looked at.
        """
        from helpers.pyscope import STATE_ABSENT
        if ps_state.state == STATE_ABSENT:
            return "   install with:  uv tool install --editable <PyScope checkout>"
        return "   per-project actions: right-click a project → 🔬 PyScope"

    def _tokensave_mcp_wired(self) -> bool:
        """Lightweight presence-check for the tokensave MCP entry in
        ~/.claude.json. Mirrors _claude_code_mcp_has_codegraph's shape
        but for tokensave; defers to a literal-key/command match rather
        than the full classifier (which is wrapper-aware)."""
        import json
        p = os.path.expanduser("~/.claude.json")
        if not os.path.isfile(p):
            return False
        try:
            with open(p, "r", encoding="utf-8") as fh:
                cfg = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return False
        servers = (cfg or {}).get("mcpServers") or {}
        for key, entry in servers.items():
            if isinstance(key, str) and "tokensave" in key.lower():
                return True
            if isinstance(entry, dict):
                cmd = entry.get("command")
                if isinstance(cmd, str) and "tokensave" in cmd.lower():
                    return True
        return False

    def _apply_row_state(self, tool_id: str, installed: bool,
                         bin_text: str, bin_fg: str,
                         mcp_text: str, mcp_fg: str) -> None:
        widgets = self._tool_widgets[tool_id]
        widgets["bin_lbl"].configure(text=bin_text, fg=bin_fg)
        widgets["mcp_lbl"].configure(text=mcp_text, fg=mcp_fg)
        busy = self._row_busy[tool_id]
        # A status-only row has none of these. Same rule the per-tool extra
        # buttons already follow: check membership, never index blindly.
        if "install_btn" in widgets:
            widgets["install_btn"].configure(
                state=tk.NORMAL if (not installed and not busy) else tk.DISABLED)
        for k in ("update_btn", "uninstall_btn"):
            if k in widgets:
                widgets[k].configure(
                    state=tk.NORMAL if (installed and not busy) else tk.DISABLED)
        if "locate_btn" in widgets:
            # Always live: pointing at a binary is how a row reporting "not
            # installed" gets corrected, so gating it on `installed` would
            # disable it exactly when it is needed.
            widgets["locate_btn"].configure(
                state=tk.DISABLED if busy else tk.NORMAL)
        # Agent wiring / daemon management need the binary present, same
        # rule as update/uninstall.
        #
        # servers_btn is deliberately NOT in this list. `tokensave serve`
        # processes outlive the binary being moved or uninstalled, and an
        # orphan still holding a database lock is precisely what someone
        # opens that dialog to hunt down — gating it on "installed" would
        # disable it exactly when it is most needed.
        for k in ("wire_btn", "refresh_btn", "daemons_btn"):
            if k in widgets:
                widgets[k].configure(
                    state=tk.NORMAL if (installed and not busy) else tk.DISABLED)

    def _set_row_busy(self, tool_id: str, busy: bool, label: str = "") -> None:
        """G-G: synchronously disable all action buttons + optionally retitle.

        Called BEFORE spawning a worker thread so a double-click can't
        spawn a second worker. The worker's ``finally`` block always
        calls this with busy=False on completion (success or exception).
        """
        self._row_busy[tool_id] = busy
        buttons = self._row_buttons(tool_id)
        state = tk.DISABLED if busy else tk.NORMAL
        for _key, btn in buttons:
            btn.configure(state=state)
        if busy and label:
            self._retitle_active_button(buttons, label)
        elif not busy:
            for key, btn in buttons:
                btn.configure(text=_BTN_DEFAULT_TEXT[key])

    def _row_buttons(self, tool_id: str) -> list:
        """(key, widget) pairs for the action buttons this row actually has.

        wire_btn / refresh_btn exist on the tokensave row only, so callers
        must never index button keys blindly — going through here is what
        keeps the codegraph row from raising KeyError.
        """
        widgets = self._tool_widgets[tool_id]
        return [(k, widgets[k]) for k in _BTN_KEYS if k in widgets]

    @staticmethod
    def _retitle_active_button(buttons: list, label: str) -> None:
        """Rename the in-flight button to '<label>…' (cosmetic, best-effort)."""
        prefix = label.lower().rstrip("…")[:3]
        for key, btn in buttons:
            if key.startswith(prefix):
                btn.configure(text=f"{label}…")
                return

    # ── Log helpers ───────────────────────────────────────────────────────────

    def _log(self, line: str) -> None:
        try:
            self._log_txt.configure(state=tk.NORMAL)
            self._log_txt.insert(tk.END, line + "\n")
            self._log_txt.see(tk.END)
            self._log_txt.configure(state=tk.DISABLED)
        except tk.TclError:
            pass

    def _log_threadsafe(self, line: str) -> None:
        """Log from a worker thread.

        Passed to the install helpers as their ``on_log`` callback, so it runs
        on the worker — the AST guard cannot see that, since the call is
        indirect, which is exactly why it goes through the queue too.
        """
        self._post(self._log, line)

    # ── Action dispatchers ────────────────────────────────────────────────────

    def _on_locate(self, tool_id: str) -> None:
        """Point a status-only row at its binary and persist the choice.

        The manager cannot install PyScope, so this is the whole remedy a
        "not installed" row offers: say where it is. Writes the same config
        key Settings writes, then refreshes so the row reports the result of
        the choice rather than the intention behind it.
        """
        if tool_id != "pyscope":
            return
        path = filedialog.askopenfilename(
            title="Select pyscope executable",
            filetypes=[("Executable", "*.exe;*.cmd;*.bat"), ("All", "*.*")],
            initialdir=os.path.join(os.path.expanduser("~"), ".local", "bin"),
            parent=self)
        if not path:
            return
        self._cfg.raw["pyscope_exe"] = path
        self._cfg.save()
        self._cfg.refresh_derived()
        self._log(f"pyscope: located at {path}")
        self._refresh_state()

    def _on_install(self, tool_id: str) -> None:
        if tool_id == "tokensave":
            self._install_tokensave()
        elif tool_id == "codegraph":
            self._install_codegraph()

    def _on_update(self, tool_id: str) -> None:
        if tool_id == "tokensave":
            self._update_tokensave()
        elif tool_id == "codegraph":
            self._update_codegraph()

    def _on_uninstall(self, tool_id: str) -> None:
        if tool_id == "tokensave":
            self._uninstall_tokensave()
        elif tool_id == "codegraph":
            self._uninstall_codegraph()

    # ── Daemon management (codegraph only) ──────────────────────────────────

    def _on_manage_codegraph_daemons(self) -> None:
        """Open the daemon list/stop dialog.

        Daemon listing is GLOBAL (every project's daemon, not just a selected
        one), so — unlike the codegraph lifecycle actions below — this needs
        no path argument and no project-selection precondition.
        """
        cg_exe = self._cfg.codegraph_exe
        if not cg_exe or not os.path.isfile(cg_exe):
            messagebox.showerror("Not installed",
                                 "codegraph is not currently installed.",
                                 parent=self)
            return
        # Lazy import (Rule 6) — dialog-to-dialog imports stay off the
        # module load graph until actually needed.
        from dialogs.codegraph_daemon_manager import CodegraphDaemonManagerDialog
        CodegraphDaemonManagerDialog(self, self._cfg)

    def _on_manage_tokensave_servers(self) -> None:
        """Open the tokensave server list.

        Unlike the CodeGraph equivalent, a missing binary is not a hard stop:
        `tokensave serve` processes outlive the binary being moved or
        uninstalled, and those orphans holding a database lock are exactly
        what someone opens this dialog to find. Without a configured path the
        helper falls back to matching on image name, which is weaker but still
        useful -- and it will not offer Stop on anything it cannot identify.
        """
        from dialogs.tokensave_daemon_manager import TokensaveDaemonManagerDialog
        TokensaveDaemonManagerDialog(self, self._cfg)

    # ── Codegraph lifecycle ───────────────────────────────────────────────────

    def _install_codegraph(self) -> None:
        npm = _detect_npm()
        if not npm:
            messagebox.showerror(
                "npm not found",
                "npm is required to install codegraph. Install Node.js "
                "18+ first (https://nodejs.org) and reopen Tool Manager.",
                parent=self)
            return
        # G-G: disable BEFORE spawning the worker.
        self._set_row_busy("codegraph", True, "Install")
        self._log("--- codegraph: install ---")

        def _worker():
            try:
                ok, _ = install_codegraph(npm, on_log=self._log_threadsafe)
                if ok:
                    # G-B: use the fallback chain to find the new binary.
                    found = detect_codegraph_after_install(npm)
                    if found:
                        self._cfg.raw["codegraph_exe"] = found
                        try:
                            self._cfg.save()
                        except Exception:
                            pass
                        self._log_threadsafe(f"✓ codegraph_exe set to {found}")
                    else:
                        self._log_threadsafe(
                            "⚠ Install succeeded but binary not yet on PATH. "
                            "Restart the manager so PATH refreshes, then "
                            "click Check again in Settings.")
                else:
                    self._log_threadsafe(
                        "✗ codegraph install failed — see output above.")
            finally:
                self._post(self._set_row_busy, "codegraph", False)
                self._post(self._refresh_state)

        threading.Thread(target=_worker, daemon=True).start()

    def _update_codegraph(self) -> None:
        npm = _detect_npm()
        if not npm:
            messagebox.showerror("npm not found",
                                 "npm not detected.", parent=self)
            return
        self._set_row_busy("codegraph", True, "Update")
        self._log("--- codegraph: update ---")

        def _worker():
            try:
                ok, _ = update_codegraph(npm, on_log=self._log_threadsafe)
                if not ok:
                    self._log_threadsafe("✗ Update failed.")
            finally:
                self._post(self._set_row_busy, "codegraph", False)
                self._post(self._refresh_state)

        threading.Thread(target=_worker, daemon=True).start()

    def _uninstall_codegraph(self) -> None:
        npm = _detect_npm()
        if not npm:
            messagebox.showerror("npm not found",
                                 "npm not detected.", parent=self)
            return
        cg_exe = self._cfg.codegraph_exe or _detect_codegraph()
        if not cg_exe or not os.path.isfile(cg_exe):
            messagebox.showerror("Not installed",
                                 "codegraph is not currently installed.",
                                 parent=self)
            return
        if not messagebox.askyesno(
                "Uninstall CodeGraph?",
                "This will:\n"
                "  1. Remove CodeGraph from your AI agents' MCP servers\n"
                "  2. Uninstall the codegraph npm package\n"
                "  3. Clear the codegraph_exe path in Settings\n\n"
                "Per-project .codegraph/ indexes stay where they are — "
                "delete them manually if you also want to free that "
                "disk space.",
                parent=self, default="no"):
            return
        self._set_row_busy("codegraph", True, "Uninstall")
        self._log("--- codegraph: uninstall (cascading) ---")

        def _worker():
            try:
                # G-D step 1: MCP cleanup — NON-FATAL
                wired, _key = _claude_code_mcp_has_codegraph()
                if wired:
                    self._log_threadsafe(
                        "→ Stripping codegraph from AI-agent MCP configs…")
                    try:
                        r = subprocess.run(
                            [cg_exe, "uninstall"],
                            capture_output=True, text=True, timeout=60,
                            creationflags=CREATE_NO_WINDOW,
                            encoding="utf-8", errors="replace")
                        if r.returncode != 0:
                            self._log_threadsafe(
                                f"⚠ MCP cleanup failed (rc={r.returncode}): "
                                f"{(r.stdout or r.stderr or '').strip()[:200]}\n"
                                "  Continuing with binary uninstall — you "
                                "may need to manually remove the codegraph "
                                "entry from ~/.claude.json afterwards.")
                        else:
                            self._log_threadsafe("✓ MCP cleanup complete.")
                    except (OSError, subprocess.TimeoutExpired) as exc:
                        self._log_threadsafe(
                            f"⚠ MCP cleanup error: {exc}. Continuing.")
                # G-D step 2: binary uninstall — FATAL
                self._log_threadsafe("→ Removing the codegraph npm package…")
                ok, _ = uninstall_codegraph(npm, on_log=self._log_threadsafe)
                if not ok:
                    self._log_threadsafe(
                        "✗ Binary uninstall failed. Stopping; "
                        "codegraph_exe path NOT cleared.")
                    return
                # G-F: explicit save
                _persist_cfg_clear(self._cfg, "codegraph_exe")
                self._log_threadsafe("✓ Uninstall complete.")
            finally:
                self._post(self._set_row_busy, "codegraph", False)
                self._post(self._refresh_state)

        threading.Thread(target=_worker, daemon=True).start()

    # ── Agent wiring (tokensave only) ─────────────────────────────────────────

    def _on_wire_agents(self) -> None:
        """Open the per-agent picker for `tokensave install --agent <id>`."""
        ts_exe = self._cfg.tokensave_exe
        if not ts_exe or not os.path.isfile(ts_exe):
            messagebox.showerror("Not installed",
                                 "tokensave is not currently installed.",
                                 parent=self)
            return
        # Lazy import (Rule 6) — keeps dialog-to-dialog imports off the
        # module load graph.
        from dialogs.tokensave_mcp_picker import TokensaveMCPPickerDialog
        TokensaveMCPPickerDialog(self, self._cfg, on_done=self._refresh_state)

    def _on_refresh_agents(self) -> None:
        """Run bare `tokensave reinstall` — refreshes every already-wired agent.

        This is the one-click repair for stale agent config (e.g. hook entries
        left in an outdated shape by an older tokensave). It only touches
        agents that are ALREADY installed, so it can't wire up something new.
        """
        ts_exe = self._cfg.tokensave_exe
        if not ts_exe or not os.path.isfile(ts_exe):
            messagebox.showerror("Not installed",
                                 "tokensave is not currently installed.",
                                 parent=self)
            return
        if not messagebox.askyesno(
                "Refresh agent config?",
                "Run `tokensave reinstall` to refresh settings for every "
                "agent tokensave is already wired into?\n\n"
                "This rewrites MCP entries, hooks, and tool permissions in "
                "those agents' config files to the current shape. It will not "
                "add any agent that isn't already set up.",
                parent=self, default="no"):
            return

        self._set_row_busy("tokensave", True, "Refresh")
        self._log("--- tokensave: reinstall (refresh wired agents) ---")

        def _worker():
            try:
                r = subprocess.run(
                    [ts_exe, "reinstall"],
                    capture_output=True, text=True, timeout=120,
                    creationflags=CREATE_NO_WINDOW,
                    encoding="utf-8", errors="replace")
                out = ((r.stdout or "") + (r.stderr or "")).strip()
                for line in out.splitlines():
                    if line.strip():
                        self._log_threadsafe(f"  {line.rstrip()}")
                if r.returncode == 0:
                    self._log_threadsafe("✓ Agent config refreshed.")
                else:
                    self._log_threadsafe(
                        f"✗ reinstall failed (rc={r.returncode}).")
            except subprocess.TimeoutExpired:
                self._log_threadsafe("✗ reinstall timed out after 120s.")
            except (OSError, FileNotFoundError) as exc:
                self._log_threadsafe(f"✗ Could not launch tokensave: {exc}")
            finally:
                self._post(self._set_row_busy, "tokensave", False)
                self._post(self._refresh_state)

        threading.Thread(target=_worker, daemon=True).start()

    # ── Tokensave lifecycle ───────────────────────────────────────────────────

    def _install_tokensave(self) -> None:
        self._set_row_busy("tokensave", True, "Install")
        self._log("--- tokensave: install (GitHub-release download) ---")

        def _worker():
            try:
                ok, result = install_tokensave_via_download(
                    on_log=self._log_threadsafe)
                if ok:
                    # `result` is the path to tokensave.exe
                    self._cfg.raw["tokensave_exe"] = result
                    try:
                        self._cfg.save()
                    except Exception:
                        pass
                    self._log_threadsafe(
                        f"✓ tokensave_exe set to {result}")
                else:
                    # G-E friendly rate-limit message
                    if result == "rate_limit":
                        self._post(lambda: messagebox.showwarning(
                            "GitHub rate limit",
                            "GitHub is rate-limiting this IP "
                            "(anonymous 60 requests/hour).\n\n"
                            "Wait an hour or download manually from:\n\n"
                            f"  {releases_human_url()}",
                            parent=self))
                    elif result == "zip_slip":
                        self._post(lambda: messagebox.showerror(
                            "Refused to extract archive",
                            "The downloaded archive contained a "
                            "suspicious member (parent traversal or "
                            "absolute path). Install aborted as a safety "
                            "measure. Try again later — this typically "
                            "indicates an upstream issue, not a real "
                            "attack.",
                            parent=self))
                    elif result == "not_a_zip":
                        self._post(lambda: messagebox.showwarning(
                            "Bad download",
                            "Downloaded file is not a valid zip "
                            "(possibly a transient GitHub error). "
                            "Try again in a few moments.",
                            parent=self))
                    else:
                        self._log_threadsafe(
                            f"✗ Install failed: {result}")
            finally:
                self._post(self._set_row_busy, "tokensave", False)
                self._post(self._refresh_state)

        threading.Thread(target=_worker, daemon=True).start()

    def _update_tokensave(self) -> None:
        ts_exe = self._cfg.tokensave_exe
        if not ts_exe or not os.path.isfile(ts_exe):
            messagebox.showerror("Not installed",
                                 "tokensave is not currently installed.",
                                 parent=self)
            return
        self._set_row_busy("tokensave", True, "Update")
        self._log("--- tokensave: upgrade ---")

        def _worker():
            try:
                # tokensave has its own self-upgrade command — reuse it
                # rather than re-downloading from GitHub.
                try:
                    proc = subprocess.Popen(
                        [ts_exe, "upgrade"],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding="utf-8", errors="replace",
                        creationflags=CREATE_NO_WINDOW,
                    )
                    if proc.stdout is not None:
                        for line in proc.stdout:
                            self._log_threadsafe(line.rstrip())
                    proc.wait(timeout=300)
                    ok = proc.returncode == 0
                except subprocess.TimeoutExpired:
                    proc.kill()
                    ok = False
                    self._log_threadsafe("[timed out after 300s]")
                except (FileNotFoundError, OSError) as exc:
                    ok = False
                    self._log_threadsafe(f"launch error: {exc}")
                if not ok:
                    self._log_threadsafe("✗ Upgrade failed.")
            finally:
                self._post(self._set_row_busy, "tokensave", False)
                self._post(self._refresh_state)

        threading.Thread(target=_worker, daemon=True).start()

    def _uninstall_tokensave(self) -> None:
        ts_exe = self._cfg.tokensave_exe
        if not ts_exe or not os.path.isfile(ts_exe):
            messagebox.showerror("Not installed",
                                 "tokensave is not currently installed.",
                                 parent=self)
            return
        mgmt = is_manager_installed(ts_exe)
        msg = (
            "This will:\n"
            "  1. Remove tokensave from your AI agents' MCP servers\n"
            "  2. " + ("Delete the manager-managed binary at "
                         f"{ts_exe}\n" if mgmt else
                         "NOT delete the binary (it's outside the "
                         "manager-owned dir — delete it yourself if "
                         "you want)\n") +
            "  3. Clear the tokensave_exe path in Settings\n\n"
            "Per-project .tokensave/ indexes stay where they are."
        )
        if not messagebox.askyesno(
                "Uninstall tokensave?", msg,
                parent=self, default="no"):
            return
        self._set_row_busy("tokensave", True, "Uninstall")
        self._log("--- tokensave: uninstall (cascading) ---")

        def _worker():
            try:
                # G-D step 1: MCP cleanup via tokensave's own uninstall — NON-FATAL
                self._log_threadsafe(
                    "→ Stripping tokensave from AI-agent MCP configs…")
                try:
                    r = subprocess.run(
                        [ts_exe, "uninstall"],
                        capture_output=True, text=True, timeout=60,
                        creationflags=CREATE_NO_WINDOW,
                        encoding="utf-8", errors="replace")
                    if r.returncode != 0:
                        self._log_threadsafe(
                            f"⚠ MCP cleanup failed (rc={r.returncode}): "
                            f"{(r.stdout or r.stderr or '').strip()[:200]}\n"
                            "  Continuing with binary removal.")
                    else:
                        self._log_threadsafe("✓ MCP cleanup complete.")
                except (OSError, subprocess.TimeoutExpired) as exc:
                    self._log_threadsafe(
                        f"⚠ MCP cleanup error: {exc}. Continuing.")

                # G-D step 2: binary removal — FATAL only if manager-owned
                if mgmt:
                    self._log_threadsafe(
                        f"→ Removing manager-managed binary dir "
                        f"{manager_install_dir()}…")
                    try:
                        shutil.rmtree(manager_install_dir(),
                                       ignore_errors=False)
                        self._log_threadsafe("✓ Binary directory removed.")
                    except OSError as exc:
                        self._log_threadsafe(
                            f"✗ Could not remove binary dir: {exc}")
                        return
                else:
                    self._log_threadsafe(
                        f"→ Binary at {ts_exe} is outside the "
                        "manager-owned dir — not deleted. Clearing "
                        "cfg path only.")
                # G-F: explicit save
                _persist_cfg_clear(self._cfg, "tokensave_exe")
                self._log_threadsafe("✓ Uninstall complete.")
            finally:
                self._post(self._set_row_busy, "tokensave", False)
                self._post(self._refresh_state)

        threading.Thread(target=_worker, daemon=True).start()
