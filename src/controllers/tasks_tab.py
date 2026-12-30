"""TasksController — owns the Tasks tab.

Three views, chosen from the toolbar dropdown:
  - Active sessions (the default): the Claude Code sessions running RIGHT NOW,
    read from the process table, each with the state of its tokensave server
    (`helpers/live_sessions`). This is the only view that is about the present.
  - History & worktrees: git worktrees for the selected project (merge / delete
    / open actions) and past Claude Code / Cursor sessions across all indexed
    projects, read from TRANSCRIPT FILES. A session that is running now is
    marked ▶; otherwise the dot only means "modified in the last five minutes".
  - MCP servers: the tokensave servers and CodeGraph daemons running right now
    (`helpers/mcp_runtime_rows`), per PROJECT. Read-only; stopping stays in the
    daemon manager dialogs.

Layout: a compact toolbar row above a ttk.Panedwindow with two resizable panes
(history), or a single list (the other two).
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from types import SimpleNamespace
from typing import TYPE_CHECKING, Callable

from constants import C, CREATE_NO_WINDOW
from theme import UiPumpMixin, _Tooltip
from helpers import cursor_daemon
from helpers import cursor_transcript
from helpers import live_sessions as live
from helpers.claude_tasks import scan_sessions, scan_worktrees
from helpers.cursor_tasks import scan_cursor_sessions
from helpers.mcp_runtime_rows import collect as collect_mcp_runtime
from helpers.project_discovery import find_projects
from helpers.worktree_cleanup import (
    LOCK_TOKENSAVE_DB,
    LOCK_WORKTREE_DIRECTORY,
    delete_orphan_directory,
    human_size,
    remove_worktree,
)

if TYPE_CHECKING:
    from state import ManagerConfig

AUTO_REFRESH_MS = 60_000  # 60 s between background refreshes

#: handoff target -> (name, config attribute of its CLI path, CLI display name)
_HANDOFF = {
    "cursor": ("Cursor", "cursor_cli_exe", "Cursor Agent CLI"),
    "claude": ("Claude", "claude_cli_exe", "Claude Code CLI"),
    # The Cursor APP: no CLI, so no config attribute; the folder is opened and a
    # message is put on the clipboard, because the app's agent cannot be launched.
    "cursor_app": ("the Cursor app", "", "Cursor app"),
    # The Claude APP: opened by a claude:// link and a message on the clipboard
    # (`helpers/claude_app`), because the app's agent cannot be launched either.
    "claude_app": ("the Claude app", "", "Claude app"),
}


def _launcher_missing(cfg, target: str) -> str:
    """Why the target cannot be launched, or "" when it can."""
    _name, exe_key, cli_name = _HANDOFF[target]
    if target == "cursor_app":
        from helpers.cursor_ide import find_cursor_exe
        if find_cursor_exe():
            return ""
        return ("Cursor.exe was not found where the Manager looks "
                "(%LOCALAPPDATA%\\Programs\\cursor). Install the Cursor app, then try again.")
    if target == "claude_app":
        from helpers import claude_app
        if claude_app.registered():
            return ""
        return ("The claude:// link is not registered on this machine, so Windows would not know "
                "which program to open. Install or start the Claude desktop app once, then try again.")
    if getattr(cfg, exe_key):
        return ""
    return f"Install the {cli_name}, or set its path in Settings, then try again."


def _handoff_folder(row: dict) -> "tuple[str, str, str]":
    """`(folder, note, error)` for a session row. A row with a recorded folder gives it (the
    caller still checks it is there). A Cursor chat whose folder was RESOLVED rather than
    recorded says how: `project_only` uses the project root, and says the chat's own checkout was
    not identified; `ambiguous` and `unmatched` have no folder and give the reason. Anything
    else returns nothing, and the caller falls back to reading the transcript."""
    cwd = row.get("cwd") or ""
    if cwd:
        return cwd, "", ""
    state = row.get("resolution") or ""
    if state == "project_only" and row.get("project_path"):
        return row["project_path"], (
            "This chat's own checkout was not identified: its workspace name looks like a "
            "scratch checkout of this project, but no known folder has that exact name (it may "
            "have been removed). The project folder is used instead, and the brief describes "
            "that folder as it is now.\n\n"), ""
    if state == "ambiguous":
        return "", "", ("Several of your known folders match this chat's workspace name, so none "
                        "is picked for you: choosing one could send the handoff into the wrong "
                        "checkout.")
    if state == "unmatched":
        return "", "", ("This chat's workspace is not one of your known projects or their "
                        "registered worktrees, so there is no folder to open. If you know where "
                        "it ran, open that folder yourself and paste the brief's path.")
    return "", "", ""


def _handoff_prompt(target: str, source: str, project: str, title: str,
                    moved: str) -> str:
    """The confirmation text. The two Cursor launches differ in what happens
    next, and the person is told which: a terminal agent starts by itself, the
    app's agent starts when they paste a message."""
    from helpers.agent_handoff import HANDOFF_DIR
    name = _HANDOFF[target][0]
    app = target.endswith("_app")
    service = "Anthropic" if target in ("claude", "claude_app") else "Cursor's service"
    if target == "claude_app":
        opening = (f"Open the Claude app on:\n{project}\n\nwith a new session, and put a "
                   f"message on your clipboard that points it at notes from the {source} "
                   f"session \"{title}\"?")
        reads = ("Claude will ask you to trust the folder (a folder opened from a link always "
                 "is untrusted), and reads the notes when it runs that message, which sends "
                 f"their contents to {service}. Claude Desktop usually starts the session in a NEW "
                 "WORKTREE of that folder, so uncommitted changes stay in the folder itself; the "
                 "message tells Claude where it is.")
    elif app:
        opening = (f"Open the Cursor app on:\n{project}\n\nand put a message on your "
                   f"clipboard that points a new chat there at notes from the {source} "
                   f"session \"{title}\"?")
        reads = ("Cursor's agent will read it when you send that message in a new chat, "
                 f"which sends its contents to {service}.")
    else:
        opening = (f"Open {name}'s agent in:\n{project}\n\nwith notes from the {source} "
                   f"session \"{title}\"?")
        reads = f"{name} will read it, which sends its contents to {service}."
    deep = (f" For a {source} chat the notes cover every prompt and how each turn ended, the "
            "plans and files the agent recorded (as attempts) and the last turn's ending, and "
            "the whole conversation is written beside them as a second file."
            if source == "Cursor" and target in ("claude", "claude_app") else "")
    return (moved + opening + f"\n\nThis writes a brief to {HANDOFF_DIR}\\ (git-ignored, "
            "this machine only) holding your prompts from that session, "
            f"secrets masked on a best-effort basis, plus {source}'s last "
            f"message and the repository state now.{deep} {reads}"
            f"\n\nThis is a handoff, not an import: {source}'s memory and "
            "the full transcript do not come across.")


def _show_app_message(tab, message: str) -> None:
    """Clipboard first, and the same text in the dialog so a clipboard that
    refuses (another program holding it) never loses it."""
    try:
        tab.clipboard_clear()
        tab.clipboard_append(message)
        copied = "It is on your clipboard."
    except tk.TclError:
        copied = "It could not be copied, so select it below."
    messagebox.showinfo(
        "Continue in the Cursor app",
        "Cursor is opening on the project. Start a NEW chat there and paste "
        f"this message (Ctrl+V). {copied}\n\n{message}\n\nIf Cursor was "
        "already open on this folder, use a new chat in that window.",
        parent=tab)

def _continue_in_claude_app(tab, prepared, folder: str) -> None:
    """Clipboard FIRST, then the link, then an honest dialog.

    The message goes on the clipboard before anything can fail, so a link Windows will not open
    leaves the person one paste from where they wanted to be. `os.startfile` returning means the
    OS accepted the link: it does not mean Claude opened, opened this folder, or filled the box,
    and the dialog says so instead of reporting success.
    """
    from helpers import claude_app
    from helpers.agent_handoff import claude_app_message
    message = claude_app_message(prepared, "cursor")
    try:
        tab.clipboard_clear()
        tab.clipboard_append(message)
        copied = "The message is on your clipboard."
    except tk.TclError:
        copied = "The message could not be copied, so select it below."
    try:
        opened, why = claude_app.open_url(claude_app.new_session_url(folder, message))
    except ValueError as exc:
        opened, why = False, f"No link was built: {exc}"
    head = ("Windows was asked to open a new Claude session on:\n%s\n\nClaude may ask you to "
            "trust the folder. If the composer is not already filled in, start a new session "
            "there and paste the message (Ctrl+V)." % folder if opened else
            f"Claude could not be opened from here ({why}).\n\nOpen the Claude app, start a "
            f"new session in:\n{folder}\nand paste the message (Ctrl+V).")
    note = f"\n\n{prepared.note}" if prepared.note else ""
    messagebox.showinfo("Continue in the Claude app",
                        f"{head}\n\n{copied}\n\n{message}{note}", parent=tab)


VIEW_LIVE = "Active sessions"
VIEW_SESSIONS = "History & worktrees"
VIEW_MCP = "MCP servers"
VIEW_AGENT = "Agent tasks"
_VIEWS = (VIEW_LIVE, VIEW_SESSIONS, VIEW_AGENT, VIEW_MCP)


class TasksController(UiPumpMixin):
    def __init__(
        self,
        notebook: ttk.Notebook,
        cfg: "ManagerConfig",
        *,
        get_project_path: Callable[[], str | None],
        get_known_paths: Callable[[], list[str]],
    ) -> None:
        self._cfg = cfg
        self._get_project_path = get_project_path
        self._get_known_paths = get_known_paths

        self._tasks_refresh_id: int = 0
        self._last_refresh_ts: float = 0.0

        self._tab = tk.Frame(notebook, bg=C["base"])
        notebook.add(self._tab, text="  📋 Tasks  ")

        self._build()
        self._start_ui_pump()
        self._tab.after(AUTO_REFRESH_MS, self._maybe_refresh)

    def _ui_host(self):
        return self._tab

    # ── Build ──────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        tab = self._tab

        # Toolbar row
        toolbar = tk.Frame(tab, bg=C["base"])
        toolbar.pack(fill=tk.X, padx=6, pady=(6, 0))
        refresh_btn = ttk.Button(toolbar, text="⟳ Refresh", command=self._refresh)
        refresh_btn.pack(side=tk.RIGHT)
        _Tooltip(refresh_btn,
                 "Re-scan the current view.\n\n"
                 "Reads only — nothing is created, merged, deleted or stopped.")

        tk.Label(toolbar, text="View:", bg=C["base"], fg=C["subtext"]
                 ).pack(side=tk.LEFT)
        self._view_var = tk.StringVar(value=VIEW_LIVE)
        self._view_combo = ttk.Combobox(
            toolbar, textvariable=self._view_var, values=_VIEWS,
            state="readonly", width=22)
        self._view_combo.pack(side=tk.LEFT, padx=(4, 0))
        self._view_combo.bind("<<ComboboxSelected>>", self._on_view_changed)
        _Tooltip(self._view_combo,
                 "Active sessions: Claude Code sessions running now, and\n"
                 "whether tokensave is serving each one.\n"
                 "History & worktrees: past sessions (transcript files).\n"
                 "MCP servers: which tokensave / CodeGraph servers are\n"
                 "running right now, per project.")

        # Only shown in the MCP view; packed after Refresh so it sits left of it.
        self._manage_btn = ttk.Menubutton(toolbar, text="Manage…")
        manage_menu = tk.Menu(self._manage_btn, tearoff=0)
        manage_menu.add_command(label="tokensave servers…",
                                command=self._open_tokensave_manager)
        manage_menu.add_command(label="CodeGraph daemons…",
                                command=self._open_codegraph_manager)
        self._manage_btn["menu"] = manage_menu

        # History & worktrees view (built hidden; shown by the dropdown)
        self._sessions_view = ttk.Panedwindow(tab, orient=tk.VERTICAL)

        self._wt_frame = ttk.LabelFrame(self._sessions_view, text="Worktrees")
        sess_frame = ttk.LabelFrame(
            self._sessions_view,
            text="Past Claude sessions (transcript files) — ▶ = running now")
        self._sessions_view.add(self._wt_frame, weight=1)
        self._sessions_view.add(sess_frame, weight=3)

        self._build_worktrees_panel(self._wt_frame)
        self._build_sessions_panel(sess_frame)

        # MCP servers view (built hidden; shown by the dropdown)
        self._mcp_view = ttk.LabelFrame(tab, text="Running MCP servers")
        self._build_mcp_panel(self._mcp_view)
        self._mcp_req_id: int = 0

        # Delegated agent tasks (built hidden; off until Settings turns it on).
        from controllers.orchestration_ctrl import AgentTasksPanel
        self._agent_view = ttk.LabelFrame(tab, text="Delegated agent tasks")
        self.agent_tasks = AgentTasksPanel(
            self._agent_view, self._cfg, get_project_path=self._get_project_path)

        # Active sessions view: the default, so it is the one packed now.
        self._live_view = ttk.LabelFrame(tab, text="Running sessions")
        self._build_live_panel(self._live_view)
        self._live_req_id: int = 0
        self._live_ids: frozenset = frozenset()
        self._live_view.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self._manage_btn.pack(side=tk.RIGHT, padx=(0, 6))

    def _build_worktrees_panel(self, parent: tk.Widget) -> None:
        cols = ("branch", "head", "path")
        self._wt_tree = ttk.Treeview(parent, columns=cols, show="headings", height=4)
        self._wt_tree.heading("branch", text="Branch")
        self._wt_tree.heading("head", text="Head")
        self._wt_tree.heading("path", text="Path")
        self._wt_tree.column("branch", width=160, minwidth=80)
        self._wt_tree.column("head", width=70, minwidth=60)
        self._wt_tree.column("path", width=340, minwidth=120)

        vsb = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self._wt_tree.yview)
        self._wt_tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self._wt_tree.pack(fill=tk.BOTH, expand=True)

        # Context menu
        self._wt_menu = tk.Menu(self._wt_tree, tearoff=0)
        self._wt_menu.add_command(label="Open Folder", command=self._wt_open_folder)
        self._wt_menu.add_command(label="Merge into current branch", command=self._wt_merge)
        self._wt_menu.add_separator()
        self._wt_menu.add_command(label="Delete Worktree", command=self._wt_delete)

        self._wt_tree.bind("<Button-3>", self._wt_right_click)

    def _build_sessions_panel(self, parent: tk.Widget) -> None:
        # Filters: which agent, which project, and whether rows sit under their project.
        # Session-only state (no config key); a change re-lays the rows already read.
        from helpers import session_groups as sg
        bar = tk.Frame(parent, bg=C["base"])
        bar.pack(fill=tk.X, padx=6, pady=(4, 2))
        again = lambda *_: self._update_sess_tree(self._sess_raw, self._live_ids)  # noqa: E731
        self._sess_agent_var = tk.StringVar(value=sg.AGENT_ALL)
        self._sess_project_var = tk.StringVar(value=sg.PROJECT_ALL)
        self._sess_group_var = tk.BooleanVar(value=True)
        tk.Label(bar, text="Agent:", bg=C["base"], fg=C["subtext"]).pack(side=tk.LEFT)
        agent_box = ttk.Combobox(bar, textvariable=self._sess_agent_var, values=sg.AGENTS,
                                 state="readonly", width=12)
        agent_box.pack(side=tk.LEFT, padx=(4, 10))
        agent_box.bind("<<ComboboxSelected>>", again)
        tk.Label(bar, text="Project:", bg=C["base"], fg=C["subtext"]).pack(side=tk.LEFT)
        self._sess_project_combo = ttk.Combobox(
            bar, textvariable=self._sess_project_var, values=(sg.PROJECT_ALL,),
            state="readonly", width=26)
        self._sess_project_combo.pack(side=tk.LEFT, padx=(4, 10))
        self._sess_project_combo.bind("<<ComboboxSelected>>", again)
        ttk.Checkbutton(bar, text="Group by project", variable=self._sess_group_var,
                        command=again).pack(side=tk.LEFT)
        self._sess_note = tk.Label(bar, text="", bg=C["base"], fg=C["overlay0"], anchor="w")
        self._sess_note.pack(side=tk.LEFT, padx=(12, 0))
        _Tooltip(agent_box, "Show only Claude or only Cursor sessions.")
        _Tooltip(self._sess_project_combo,
                 "Show one project. A worktree counts under its repository.")
        self._sess_raw: list = []
        self._sess_structure: tuple = ()

        cols = ("status", "agent", "title", "project", "activity")
        self._sess_tree = ttk.Treeview(parent, columns=cols, show="tree headings")
        self._sess_tree.heading("#0", text="Project")
        self._sess_tree.column("#0", width=260, minwidth=0, stretch=False)
        self._sess_tree.heading("status", text="")
        self._sess_tree.heading("agent", text="Agent")
        self._sess_tree.heading("title", text="Title")
        self._sess_tree.heading("project", text="Project")
        self._sess_tree.heading("activity", text="Last Activity")
        self._sess_tree.column("status", width=24, minwidth=24, stretch=False)
        self._sess_tree.column("agent", width=64, minwidth=50, stretch=False)
        self._sess_tree.column("title", width=260, minwidth=100)
        self._sess_tree.column("project", width=180, minwidth=80)
        self._sess_tree.column("activity", width=130, minwidth=80)

        vsb = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self._sess_tree.yview)
        self._sess_tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self._sess_tree.pack(fill=tk.BOTH, expand=True)

        self._sess_tree.bind("<Double-1>", self._sess_open_folder)

        # Scanned rows by iid: the Treeview holds display text only, and a
        # handoff needs the transcript path the scanner found.
        self._sess_rows: dict[str, dict] = {}
        self._sess_menu = tk.Menu(self._sess_tree, tearoff=0)
        self._sess_menu.add_command(label="Continue in Cursor (terminal)…",
                                    command=self._sess_continue_in_cursor)
        self._sess_menu.add_command(
            label="Continue in Cursor app…",
            command=lambda: self._sess_hand_off("cursor_app"))
        self._sess_menu.add_command(label="Continue in Claude (terminal)…",
                                    command=self._sess_continue_in_claude)
        self._sess_menu.add_command(
            label="Continue in Claude app…",
            command=lambda: self._sess_hand_off("claude_app"))
        self._sess_menu.add_command(label="Open folder in Cursor",
                                    command=self._sess_open_in_cursor_app)
        self._sess_tree.bind("<Button-3>", self._sess_right_click)

    def _build_mcp_panel(self, parent: tk.Widget) -> None:
        self._mcp_summary = tk.Label(
            parent, text="Not scanned yet.", anchor="w", justify=tk.LEFT,
            bg=C["base"], fg=C["text"], wraplength=1200)
        self._mcp_summary.pack(fill=tk.X, padx=8, pady=(6, 0))
        tk.Label(
            parent, anchor="w", justify=tk.LEFT, bg=C["base"], fg=C["overlay0"],
            wraplength=1200,
            text="Servers belong to a project, not to one session — this view "
                 "cannot say which Claude window started which server. "
                 "'guess' rows are inferred from timing, not confirmed.",
        ).pack(fill=tk.X, padx=8, pady=(0, 4))

        cols = ("server", "project", "pid", "started", "version", "attribution")
        self._mcp_tree = ttk.Treeview(parent, columns=cols, show="headings")
        for col, text, width in (
                ("server", "Server", 80), ("project", "Project", 420),
                ("pid", "PID", 60), ("started", "Started", 110),
                ("version", "Version", 70), ("attribution", "Project is…", 110)):
            self._mcp_tree.heading(col, text=text)
            self._mcp_tree.column(col, width=width, minwidth=50,
                                  stretch=(col == "project"))
        self._mcp_tree.tag_configure("guess", foreground=C["yellow"])
        vsb = ttk.Scrollbar(parent, orient=tk.VERTICAL,
                            command=self._mcp_tree.yview)
        self._mcp_tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self._mcp_tree.pack(fill=tk.BOTH, expand=True)

    def _build_live_panel(self, parent: tk.Widget) -> None:
        self._live_summary = tk.Label(
            parent, text="Not scanned yet.", anchor="w", justify=tk.LEFT,
            bg=C["base"], fg=C["text"], wraplength=1200)
        self._live_summary.pack(fill=tk.X, padx=8, pady=(6, 0))
        tk.Label(
            parent, anchor="w", justify=tk.LEFT, bg=C["base"], fg=C["overlay0"],
            wraplength=1200,
            text="Sessions started by the Claude desktop app, grouped by project "
                 "(a worktree counts under its repository). A session started "
                 "from a terminal is not detected yet. “serving this folder” "
                 "means tokensave's own registry says its server is on the "
                 "session's folder; “?” means that could not be established; "
                 "“inferred” means tokensave did not state which project a "
                 "server serves, so the Manager worked it out and it may be wrong.",
        ).pack(fill=tk.X, padx=8, pady=(0, 4))

        # Packed first so the table, which expands, cannot push it out of view.
        bottom = tk.Frame(parent, bg=C["base"])
        bottom.pack(side=tk.BOTTOM, fill=tk.X)
        bar = tk.Frame(bottom, bg=C["base"])
        strays_label = tk.Label(bar, anchor="w", bg=C["base"], fg=C["overlay0"])
        strays_label.pack(side=tk.LEFT, padx=(8, 4))
        strays_btn = ttk.Button(bar, text="Show", width=6)
        strays_btn.pack(side=tk.LEFT)
        strays_tree = ttk.Treeview(
            bottom, columns=("server", "started", "pid"), show="headings", height=4)
        for col, text, width, stretch in (
                ("server", "tokensave server", 380, True),
                ("started", "Running for", 90, False), ("pid", "PID", 60, False)):
            strays_tree.heading(col, text=text)
            strays_tree.column(col, width=width, minwidth=50, stretch=stretch)
        strays_tree.tag_configure("unsure", foreground=C["yellow"])

        cursor_label = tk.Label(bottom, anchor="w", justify=tk.LEFT, bg=C["base"],
                                fg=C["text"], wraplength=1200)
        cursor_tree = ttk.Treeview(
            bottom, columns=("folder", "title", "written"), show="headings", height=4)
        for col, text, width, stretch in (
                ("folder", "Folder", 340, True), ("title", "Title", 300, True),
                ("written", "Last written", 110, False)):
            cursor_tree.heading(col, text=text)
            cursor_tree.column(col, width=width, minwidth=50, stretch=stretch)

        cols = ("project", "title", "started", "model", "tokensave", "pid")
        tree = ttk.Treeview(parent, columns=cols, show="tree headings")
        tree.heading("#0", text="Project")
        tree.column("#0", width=220, minwidth=120, stretch=False)
        for col, text, width, stretch in (
                ("project", "Folder", 340, True), ("title", "Title", 200, True),
                ("started", "Running for", 90, False),
                ("model", "Model · effort", 150, False),
                ("tokensave", "tokensave server", 300, True),
                ("pid", "PID", 60, False)):
            tree.heading(col, text=text)
            tree.column(col, width=width, minwidth=50, stretch=stretch)
        tree.tag_configure("other", foreground=C["peach"])
        tree.tag_configure("unsure", foreground=C["yellow"])
        tree.tag_configure("none", foreground=C["overlay0"])
        tree.tag_configure("group", foreground=C["blue"])
        vsb = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        tree.pack(fill=tk.BOTH, expand=True)
        self._live_tree = tree
        # What must outlive a refresh lives here, not in the widgets that a
        # refresh rebuilds: which groups were collapsed, and the strays toggle.
        ui = SimpleNamespace(
            tree=tree, strays_tree=strays_tree, strays_bar=bar,
            strays_label=strays_label, strays_btn=strays_btn,
            cursor_label=cursor_label, cursor_tree=cursor_tree,
            open_groups={}, show_strays=False, n_strays=0)
        strays_btn.configure(command=lambda: _toggle_strays(ui))
        self._live_ui = ui

    # ── View switching ─────────────────────────────────────────────────────────

    def _view(self) -> str:
        return self._view_var.get()

    def _in_mcp_view(self) -> bool:
        return self._view() == VIEW_MCP

    def _on_view_changed(self, _event=None) -> None:
        view = self._view()
        for frame in (self._sessions_view, self._mcp_view, self._live_view,
                      self._agent_view):
            frame.pack_forget()
        shown = {VIEW_LIVE: self._live_view, VIEW_MCP: self._mcp_view,
                 VIEW_AGENT: self._agent_view}.get(view, self._sessions_view)
        shown.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        # The daemon managers fit both views that are about running servers.
        if view in (VIEW_SESSIONS, VIEW_AGENT):
            self._manage_btn.pack_forget()
        else:
            self._manage_btn.pack(side=tk.RIGHT, padx=(0, 6))
        self._refresh()

    def _open_tokensave_manager(self) -> None:
        from dialogs.tokensave_daemon_manager import TokensaveDaemonManagerDialog
        TokensaveDaemonManagerDialog(
            self._tab.winfo_toplevel(), self._cfg, on_done=self._refresh)

    def _open_codegraph_manager(self) -> None:
        from dialogs.codegraph_daemon_manager import CodegraphDaemonManagerDialog
        CodegraphDaemonManagerDialog(self._tab.winfo_toplevel(), self._cfg)

    # ── Refresh ────────────────────────────────────────────────────────────────

    def _refresh_mcp(self) -> None:
        self._mcp_req_id += 1
        my_id = self._mcp_req_id
        self._mcp_summary.configure(text="Scanning for running servers…")
        ts_exe = self._cfg.tokensave_exe or ""
        cg_exe = self._cfg.codegraph_exe or ""
        roots = list(self._cfg.search_roots or [])

        def _scan() -> None:
            # Project discovery walks the disk and the process scan spawns
            # PowerShell, so both belong off the Tk thread.
            projects = [p["path"] for p in find_projects(roots)]
            snap = collect_mcp_runtime(ts_exe, cg_exe, projects)

            # A worker never touches Tk: hand the result to the pump.
            self._post(self._apply_mcp_if_current, my_id, snap)

        threading.Thread(target=_scan, daemon=True).start()

    def _apply_mcp_if_current(self, req: int, snap) -> None:
        if self._mcp_req_id == req and self._tab.winfo_exists():
            self._apply_mcp(snap)

    def _refresh_live(self) -> None:
        self._live_req_id += 1
        my_id = self._live_req_id
        self._live_summary.configure(text="Looking for running sessions…")
        ts_exe = self._cfg.tokensave_exe or ""
        roots = list(self._cfg.search_roots or [])

        def _scan() -> None:
            projects = [p["path"] for p in find_projects(roots)]
            snap = live.collect(ts_exe, projects)
            recent = cursor_daemon.recent_chats(
                [t.session_id for t in cursor_transcript.list_transcripts()])
            self._post(self._apply_live_if_current, my_id, snap, recent)

        threading.Thread(target=_scan, daemon=True).start()

    def _apply_live_if_current(self, req: int, snap, recent) -> None:
        if self._live_req_id == req and self._tab.winfo_exists():
            self._apply_live(snap)
            _fill_cursor(self._live_ui, recent, time.time())

    def _apply_live(self, snap) -> None:
        self._live_summary.configure(text=snap.summary)
        _fill_live(self._live_ui, snap, time.time())
        # A failed scan leaves the history marks alone; a real zero clears them.
        if not snap.failed:
            self._live_ids = frozenset(s.session_id for s in snap.sessions
                                       if s.session_id)

    def _apply_mcp(self, snap) -> None:
        self._mcp_summary.configure(text=snap.summary)
        tree = self._mcp_tree
        tree.delete(*tree.get_children())
        for i, r in enumerate(snap.rows):
            tree.insert(
                "", tk.END, iid="srv:%d:%s:%d" % (i, r.server, r.pid),
                values=(r.server, r.project or "(unknown)", r.pid, r.started,
                        r.version, r.attribution),
                tags=("guess",) if r.attribution != "confirmed" else ())

    def _refresh(self) -> None:
        view = self._view()
        if view == VIEW_MCP:
            self._refresh_mcp()
            return
        if view == VIEW_LIVE:
            self._refresh_live()
            return
        if view == VIEW_AGENT:
            self.agent_tasks.refresh()
            return
        self._tasks_refresh_id += 1
        my_id = self._tasks_refresh_id
        path = self._get_project_path()
        known = self._get_known_paths()
        # Marking which past sessions are running costs a process scan, so it is
        # only worth it while this tab is actually on screen.
        want_live = bool(self._tab.winfo_ismapped())
        threading.Thread(
            target=self._worker, args=(my_id, path, known, want_live), daemon=True
        ).start()

    def _worker(self, req_id: int, path: str | None, known: list[str],
                want_live: bool = False) -> None:
        wt = scan_worktrees(path, self._cfg.git_exe) if path else []
        # Two scanners, one list. `scan_cursor_sessions` returns the same dict
        # shape plus an "agent" key, so this is a concatenation rather than a
        # second rendering path. It returns [] on a machine without Cursor.
        from helpers.session_groups import SCAN_LIMIT
        sess = scan_sessions(known, SCAN_LIMIT) + scan_cursor_sessions(known, SCAN_LIMIT)
        sess.sort(key=lambda row: row.get("last_activity") or 0, reverse=True)

        # None = could not look, which must not clear the marks already shown.
        running = live.running_session_ids() if want_live else None
        self._post(self._apply_if_current, req_id, wt, sess, running)

    def _apply_if_current(self, req: int, worktrees: list, sessions: list,
                          running: "frozenset | None" = None) -> None:
        if self._tasks_refresh_id == req:
            self._apply_results(worktrees, sessions, running)

    def _maybe_refresh(self) -> None:
        try:
            wt_open = bool(self._wt_menu.winfo_ismapped())
        except tk.TclError:
            wt_open = False
        # The live and MCP scans spawn PowerShell: only worth it on screen.
        hidden_scan = (self._view() != VIEW_SESSIONS
                       and not self._tab.winfo_ismapped())
        if not wt_open and not hidden_scan:
            self._refresh()
        self._tab.after(AUTO_REFRESH_MS, self._maybe_refresh)

    def on_tab_selected(self) -> None:
        # The selected project may have changed while this tab was hidden, and a
        # list read from disk is cheap, so the agent view always re-reads.
        if self._view() == VIEW_AGENT:
            self.agent_tasks.refresh()
            return
        if time.monotonic() - self._last_refresh_ts > 30:
            self._refresh()

    # ── Apply results (differential update) ────────────────────────────────────

    def _apply_results(self, worktrees: list[dict], sessions: list[dict],
                       running: "frozenset | None" = None) -> None:
        path = self._get_project_path()
        proj_name = os.path.basename(path) if path else "(no project selected)"
        self._wt_frame.configure(text=f"Worktrees — {proj_name}")

        if running is not None:
            self._live_ids = running
        self._update_wt_tree(worktrees)
        self._update_sess_tree(sessions, self._live_ids)
        self._last_refresh_ts = time.monotonic()

    def _update_wt_tree(self, worktrees: list[dict]) -> None:
        tree = self._wt_tree
        current_iids = set(tree.get_children())
        new_keys = {wt["path"] for wt in worktrees}

        # Remove stale rows (including placeholder)
        for iid in current_iids:
            if iid == "_empty" and worktrees:
                tree.delete(iid)
            elif iid not in new_keys and iid != "_empty":
                tree.delete(iid)

        if not worktrees:
            if "_empty" not in tree.get_children():
                tree.insert(
                    "",
                    tk.END,
                    iid="_empty",
                    values=("(no active worktrees — spawned task branches appear here)", "", ""),
                )
            return

        # Remove placeholder if worktrees exist
        if "_empty" in tree.get_children():
            tree.delete("_empty")

        for wt in worktrees:
            iid = wt["path"]
            vals = (wt["branch"], wt["head"], wt["path"])
            if iid in tree.get_children():
                tree.item(iid, values=vals)
            else:
                tree.insert("", tk.END, iid=iid, values=vals)

    @staticmethod
    def _sess_iid(row: dict) -> str:
        """Row identity is (agent, session_id), never the id alone.

        Two scanners now feed this tree, and nothing guarantees their ids are
        drawn from disjoint spaces. Keying on the id alone would let a Cursor
        chat and a Claude session that happen to share one silently collapse
        into a single row — or have the wrong one selected. Follows
        the project's existing iid-prefix convention (`proj:<path>`).
        """
        return "sess:%s:%s" % (row.get("agent") or "claude", row["session_id"])

    @classmethod
    def _dedupe_sessions(cls, sessions: list[dict]) -> list[dict]:
        """One row per identity, keeping the most recently active.

        A session id is not unique on disk: a worktree's transcript folder and
        its sibling can each hold a file announcing the same `sessionId`
        (measured: 1 of 342 on this machine). The scanner is right to report
        both -- they are two files -- but a Treeview iid must be unique, and
        `insert` raises TclError on a repeat. Order of first appearance is
        kept, so a list already sorted newest-first stays that way.
        """
        best: dict[str, dict] = {}
        for row in sessions:
            iid = cls._sess_iid(row)
            held = best.get(iid)
            if held is None or (row.get("last_activity") or 0) > (held.get("last_activity") or 0):
                best[iid] = row
        return list(best.values())

    def _update_sess_tree(self, sessions: list[dict],
                          running: frozenset = frozenset()) -> None:
        """Lay the rows out under the current filters. `self._sess_rows` keeps EVERY scanned
        row (a handoff needs the transcript path of one the filter hides from view), and the
        raw list is kept so a filter change re-lays rows already read instead of rescanning."""
        from helpers import session_groups as sg
        tree = self._sess_tree
        self._sess_raw = sessions
        sessions = self._dedupe_sessions(sessions)
        self._sess_rows = {self._sess_iid(s): s for s in sessions}

        def values_of(s: dict) -> tuple:
            is_live = (s.get("agent") != "cursor"
                       and str(s.get("session_id", "")).lower() in running)
            status = "▶" if is_live else ("🟢" if s["is_recent"] else "⚫")
            agent = "Cursor" if s.get("agent") == "cursor" else "Claude"
            try:
                import datetime
                activity = datetime.datetime.fromtimestamp(s["last_activity"]).strftime("%d %b %H:%M")
            except Exception:
                activity = ""
            return (status, agent, s["title"], s["project_display"], activity)

        # The controls exist only in the built window; without them the list is flat and unfiltered.
        agent = getattr(getattr(self, "_sess_agent_var", None), "get", lambda: sg.AGENT_ALL)()
        project = getattr(getattr(self, "_sess_project_var", None), "get", lambda: sg.PROJECT_ALL)()
        grouped = bool(getattr(getattr(self, "_sess_group_var", None), "get", lambda: False)())
        plan = sg.build_plan(sessions, agent, project, grouped, self._sess_iid, values_of)
        self._sess_structure = sg.apply_plan(
            tree, plan.entries, getattr(self, "_sess_structure", ()))
        combo = getattr(self, "_sess_project_combo", None)
        if combo is not None:
            combo.configure(values=(sg.PROJECT_ALL,) + plan.projects)
            if project not in plan.projects:
                self._sess_project_var.set(sg.PROJECT_ALL)       # its sessions aged out: show all
            tree.column("#0", width=260 if grouped else 0, stretch=False)
            self._sess_note.configure(text=sg.summary(plan))

    # ── Worktree actions ───────────────────────────────────────────────────────

    def _wt_right_click(self, event: tk.Event) -> None:
        row = self._wt_tree.identify_row(event.y)
        if not row or row == "_empty":
            return
        self._wt_tree.selection_set(row)
        try:
            self._wt_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._wt_menu.grab_release()

    def _wt_selected_info(self) -> dict | None:
        sel = self._wt_tree.selection()
        if not sel or sel[0] == "_empty":
            return None
        return dict(zip(("branch", "head", "path"), self._wt_tree.item(sel[0], "values")))

    def _wt_open_folder(self) -> None:
        info = self._wt_selected_info()
        if not info:
            return
        path = info["path"]
        if os.path.isdir(path):
            os.startfile(path)

    def _wt_merge(self) -> None:
        info = self._wt_selected_info()
        if not info:
            return
        project_path = self._get_project_path()
        if not project_path:
            messagebox.showerror("No project", "No project is selected.")
            return

        branch = info["branch"]
        worktree_path = info["path"]

        # Check project root is clean
        dirty_root = self._git_is_dirty(project_path)
        if dirty_root:
            messagebox.showwarning(
                "Working tree dirty",
                "Your working tree has uncommitted changes. Commit or stash them before merging.",
            )
            return

        # Check worktree itself for uncommitted changes
        dirty_wt = self._git_is_dirty(worktree_path)
        if dirty_wt:
            proceed = messagebox.askyesno(
                "Uncommitted changes in task",
                "The task has uncommitted changes in its workspace.\n"
                "Merging now will omit those changes.\n\nContinue?",
            )
            if not proceed:
                return

        confirmed = messagebox.askyesno(
            "Merge worktree branch",
            f"Merge branch '{branch}' into the current branch of:\n{project_path}\n\nContinue?",
        )
        if not confirmed:
            return

        try:
            result = subprocess.run(
                [self._cfg.git_exe, "-C", project_path, "merge", "--no-ff", branch],
                capture_output=True,
                text=True,
                timeout=30,
                creationflags=CREATE_NO_WINDOW,
            )
            if result.returncode == 0:
                messagebox.showinfo("Merge complete", f"Branch '{branch}' merged successfully.")
                self._refresh()
            else:
                messagebox.showerror("Merge failed", result.stderr or result.stdout)
        except Exception as exc:
            messagebox.showerror("Merge error", str(exc))

    def _wt_delete(self) -> None:
        info = self._wt_selected_info()
        if not info:
            return
        project_path = self._get_project_path()
        if not project_path:
            return
        worktree_path, branch = info["path"], info["branch"]

        if not messagebox.askyesno(
                "Delete worktree",
                "Delete worktree for branch '%s'?\n%s" % (branch, worktree_path),
                parent=self._tab):
            return

        res = remove_worktree(self._cfg.git_exe, project_path, worktree_path)
        if res.success:
            self._refresh()
            return

        # Git refused outright and pruned nothing — the classic dirty-worktree
        # case, where --force is genuinely the next step.
        if res.retry_would_help:
            if not self._looks_like_dirty_worktree(res.stderr):
                messagebox.showerror("Delete failed",
                                     res.stderr or "Unknown error",
                                     parent=self._tab)
                return
            if not messagebox.askyesno(
                    "Uncommitted work exists",
                    "Uncommitted work exists in this worktree.\n"
                    "Force delete? (data will be lost)",
                    icon="warning", parent=self._tab):
                return
            res = remove_worktree(self._cfg.git_exe, project_path,
                                  worktree_path, force=True)
            if res.success:
                self._refresh()
                return

        if res.is_half_state:
            self._offer_orphan_cleanup(project_path, worktree_path, res)
            return

        messagebox.showerror("Delete failed", res.stderr or "Unknown error",
                             parent=self._tab)

    @staticmethod
    def _looks_like_dirty_worktree(stderr: str) -> bool:
        text = (stderr or "").lower()
        return any(s in text for s in
                   ("is not empty", "contains untracked", "contains modified"))

    def _offer_orphan_cleanup(self, project_path: str, worktree_path: str,
                              res) -> None:
        """Explain the half-state, then offer the two things that can help.

        `git worktree remove` deregisters even when the delete fails, so at
        this point git is finished and only a directory remains. Telling the
        user to retry — what this tab used to do — sends them round a loop
        with nothing left to execute.

        The directory is NOT offered up for deletion casually: it usually
        holds the uncommitted work that caused the delete to fail, so the
        default action is to open it and look.
        """
        self._refresh()          # git's view changed; the tree should follow

        holder = {
            LOCK_TOKENSAVE_DB:
                "A tokensave server is holding this worktree's index "
                "(.tokensave/tokensave.db).\n"
                "Tool Manager → tokensave → \"Manage servers…\" can "
                "identify and stop it.\n\n"
                "After stopping it the error changes to name the folder "
                "rather than the database — that is how you know the "
                "database lock actually released.",
            LOCK_WORKTREE_DIRECTORY:
                "Something has the folder itself open — usually a "
                "terminal, an editor, or a Claude Code session running "
                "inside it.\n\n"
                "A session cannot release its own working directory; that "
                "clears when the session exits.",
        }.get(res.lock_kind,
              "Something is holding files in the folder open.")

        size = ""
        if res.signature:
            size = "\n\nThe folder still contains %d file%s (%s)." % (
                res.signature.file_count,
                "" if res.signature.file_count == 1 else "s",
                human_size(res.signature.total_bytes))

        if not messagebox.askyesno(
                "Worktree deregistered, folder remains",
                "Git has removed this worktree from its records, but could "
                "not delete the folder:\n\n%s\n\n%s%s\n\n"
                "Retrying the removal will not help — git has nothing "
                "left to do.\n\n"
                "Open the folder now to check what is in it?"
                % (worktree_path, holder, size),
                parent=self._tab):
            self._offer_orphan_delete(project_path, worktree_path, res)
            return

        if os.path.isdir(worktree_path):
            os.startfile(worktree_path)
        self._offer_orphan_delete(project_path, worktree_path, res)

    def _offer_orphan_delete(self, project_path: str, worktree_path: str,
                             res) -> None:
        """Second, separate confirmation before destroying anything.

        Deliberately a distinct prompt from the one above: "git forgot about
        this" is not evidence the contents are disposable, and the delete is
        irreversible.
        """
        if not os.path.isdir(worktree_path):
            return
        if not messagebox.askyesno(
                "Delete the leftover folder?",
                "Permanently delete this folder and everything in it?\n\n%s\n\n"
                "Anything not committed or pushed will be lost. If the lock "
                "is still held, some files may refuse to delete."
                % worktree_path,
                icon="warning", default="no", parent=self._tab):
            return
        ok, detail = delete_orphan_directory(
            self._cfg.git_exe, project_path, worktree_path, res.signature)
        if ok:
            messagebox.showinfo("Folder deleted", detail, parent=self._tab)
        else:
            messagebox.showerror("Not deleted", detail, parent=self._tab)
        self._refresh()

    def _git_is_dirty(self, path: str) -> bool:
        try:
            result = subprocess.run(
                [self._cfg.git_exe, "-C", path, "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=CREATE_NO_WINDOW,
            )
            return bool(result.stdout.strip())
        except Exception:
            return False

    # ── Session actions ────────────────────────────────────────────────────────

    def _sess_can_hand_off(self, iid: str, target: str = "cursor") -> bool:
        """A session can go to the OTHER agent: Claude rows to Cursor, and
        Cursor rows to Claude. Never to the agent it already belongs to."""
        row = self._sess_rows.get(iid)
        if not row or target not in _HANDOFF:
            return False
        return (row.get("agent") or "claude") != target.removesuffix("_app")

    def _sess_folder(self, iid: str) -> str:
        """The folder a session ran in, from its own record. `""` when the
        record has none or the folder is gone: a name is never turned back
        into a path (the encoded folder name is lossy)."""
        from helpers.claude_tasks import FOLDER_OK, resolve_session_folder
        found = resolve_session_folder((self._sess_rows.get(iid) or {}).get("cwd") or "")
        return found.path if found.state == FOLDER_OK else ""

    def _sess_right_click(self, event: tk.Event) -> None:
        row = self._sess_tree.identify_row(event.y)
        if not row or row.startswith("grp:"):         # a group header is not a session
            return
        self._sess_tree.selection_set(row)
        for index, enabled in (
                (0, self._sess_can_hand_off(row, "cursor")),
                (1, self._sess_can_hand_off(row, "cursor_app")),
                (2, self._sess_can_hand_off(row, "claude")),
                (3, self._sess_can_hand_off(row, "claude_app")),
                (4, bool(self._sess_folder(row)))):
            self._sess_menu.entryconfigure(
                index, state=tk.NORMAL if enabled else tk.DISABLED)
        try:
            self._sess_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._sess_menu.grab_release()

    def _sess_continue_in_cursor(self) -> None:
        self._sess_hand_off("cursor")

    def _sess_continue_in_claude(self) -> None:
        self._sess_hand_off("claude")

    def _sess_hand_off(self, target: str) -> None:
        """Start a handoff of the selected session to the OTHER agent.

        Three steps, each on the right thread: find where the session ran
        (file read, worker), confirm with the person (dialog, Tk), then write
        the brief (file + git, worker) and launch (Tk). Nothing is written
        before the confirmation.
        """
        sel = self._sess_tree.selection()
        iid = sel[0] if sel else ""
        row = self._sess_rows.get(iid)
        if not row or not self._sess_can_hand_off(iid, target):
            return
        missing = _launcher_missing(self._cfg, target)
        if missing:
            messagebox.showerror(f"{_HANDOFF[target][2]} not found", missing,
                                 parent=self._tab)
            return

        def _locate() -> None:
            from helpers.claude_tasks import transcript_cwd
            # A row usually carries the folder already; a Cursor chat's folder may
            # have been resolved rather than recorded (`_handoff_folder` says how);
            # a transcript read is the fallback for a Claude session whose first
            # lines lacked it.
            cwd, note, error = _handoff_folder(row)
            if error:
                self._post(lambda e=error: messagebox.showerror(
                    "Cannot continue this session", e, parent=self._tab))
                return
            cwd = cwd or transcript_cwd(row.get("path") or "")
            self._post(self._sess_handoff_confirm, row, cwd, target, note)

        threading.Thread(target=_locate, daemon=True).start()

    def _sess_handoff_confirm(self, row: dict, project: str,
                              target: str = "cursor", note: str = "") -> None:
        from helpers.claude_tasks import FOLDER_REMOVED, resolve_session_folder
        source = "Cursor" if (row.get("agent") == "cursor") else "Claude"
        found = resolve_session_folder(project)
        if not found.path:
            messagebox.showerror(
                "Cannot continue this session",
                "The folder this session ran in could not be found, so there "
                f"is nowhere to open {_HANDOFF[target][0]}.\n\n%s" % (project or "(unknown)"),
                parent=self._tab)
            return
        moved = note
        if found.state == FOLDER_REMOVED:
            moved += ("The checkout this session ran in was removed (%s), "
                      "so its repository is used instead. The brief describes "
                      "that repository as it is now.\n\n" % found.recorded)
        project = found.path
        if not messagebox.askyesno(
                f"Continue in {_HANDOFF[target][0]}",
                _handoff_prompt(target, source, project,
                                row.get("title") or "untitled", moved),
                parent=self._tab):
            return

        git_exe = self._cfg.git_exe
        origin = "cursor" if row.get("agent") == "cursor" else "claude"

        def _prepare() -> None:
            from helpers.agent_handoff import prepare
            self._post(self._sess_handoff_launch,
                       prepare(row, project, git_exe, origin), target)

        threading.Thread(target=_prepare, daemon=True).start()

    def _sess_handoff_launch(self, prepared, target: str = "cursor") -> None:
        from helpers import agent_cli
        from helpers.agent_handoff import (
            launch_claude, launch_cursor, open_in_cursor_app)
        if target == "claude_app":
            if prepared.ok:
                _continue_in_claude_app(self._tab, prepared, prepared.project_path)
                return
            ok, err = False, prepared.error
        elif target == "cursor_app":
            ok, err, message = open_in_cursor_app(prepared)
            if ok:
                _show_app_message(self._tab, message)
                return
        elif target == "claude":
            ok, err = launch_claude(prepared, self._cfg.claude_cli_exe)
        else:
            ok, err = launch_cursor(
                prepared, self._cfg.cursor_cli_exe,
                agent_cli.model_from(self._cfg, agent_cli.CURSOR))
        if not ok:
            messagebox.showerror(f"Could not continue in {_HANDOFF[target][0]}",
                                 err, parent=self._tab)

    def _sess_open_in_cursor_app(self) -> None:
        """Open the session's folder as a workspace in the Cursor APP, which is
        where its own importer lists a worktree's chats."""
        sel = self._sess_tree.selection()
        folder = self._sess_folder(sel[0]) if sel else ""
        if not folder:
            return
        from helpers.cursor_ide import open_folder
        ok, err = open_folder(folder)
        if not ok:
            messagebox.showerror("Could not open Cursor", err, parent=self._tab)

    def _sess_open_folder(self, event: tk.Event) -> None:
        sel = self._sess_tree.selection()
        if not sel or sel[0].startswith("grp:"):      # a double-click on a group just expands it
            return
        folder = self._sess_folder(sel[0])
        if folder:
            os.startfile(folder)
            return
        vals = self._sess_tree.item(sel[0], "values")
        # vals: (status, agent, title, project_display, activity)
        # We can't recover the original path from project_display alone — open
        # the first known path whose basename matches project_display.
        proj_display = vals[3] if len(vals) > 3 else ""
        known = self._get_known_paths()
        for p in known:
            if os.path.basename(p) == proj_display:
                if os.path.isdir(p):
                    os.startfile(p)
                return
        messagebox.showinfo(
            "Folder not found",
            f"Could not locate the project folder for '{proj_display}'.",
        )


# ── Active sessions view: rendering that must survive a refresh ───────────────
# Module-level on purpose: TasksController is already past the method cap.

def _is_open(tree, iid: str) -> bool:
    return bool(tree.tk.getboolean(tree.item(iid, "open")))


def _fill_cursor(ui, recent, now: float) -> None:
    """The Cursor lines under the Claude table; nothing at all where Cursor's
    agent host has never run."""
    ui.cursor_tree.delete(*ui.cursor_tree.get_children())
    ui.cursor_label.pack_forget()
    ui.cursor_tree.pack_forget()
    if not recent.note:
        return
    ui.cursor_label.configure(text=recent.note)
    ui.cursor_label.pack(fill=tk.X, padx=8, pady=(6, 0))
    for chat in recent.chats:
        ui.cursor_tree.insert("", tk.END, values=(
            chat.cwd or "(folder unknown)", chat.title or "(untitled)",
            live.age_text(chat.last_written, now) + " ago"))
    if recent.chats:
        ui.cursor_tree.pack(fill=tk.X, padx=8)


def _fill_live(ui, snap, now: float) -> None:
    """Rebuild both tables from *snap*, keeping what the person had set.

    Expansion, selection and scroll position are read from the old rows before
    they are deleted and put back on the new ones; the strays toggle lives in
    *ui*. A group that was never seen is open, a collapsed one stays collapsed.
    """
    tree, strays_tree = ui.tree, ui.strays_tree
    for iid in tree.get_children():
        ui.open_groups[iid] = _is_open(tree, iid)
    selected, strays_selected = tree.selection(), strays_tree.selection()
    top = tree.yview()[0]

    tree.delete(*tree.get_children())
    for group in live.group_sessions(snap.sessions):
        gid = "grp:" + group.key
        tree.insert("", tk.END, iid=gid, text=live.group_label(group),
                    open=ui.open_groups.get(gid, True), tags=("group",))
        for s in group.sessions:
            tag = {live.OTHER_FOLDER: "other", live.NO_SERVER: "none",
                   live.UNVERIFIED: "unsure",
                   live.MULTIPLE: "unsure"}.get(s.state, "")
            tree.insert(
                gid, tk.END, iid="live:%d" % s.pid,
                values=(s.project or "(folder unknown)", s.title or "(untitled)",
                        live.age_text(s.started_at, now), live.model_text(s),
                        live.server_text(s), s.pid),
                tags=(tag,) if tag else ())
    # Groups that are gone are forgotten, so a project that returns after a
    # real absence starts open again rather than inheriting an old collapse.
    ui.open_groups = {k: v for k, v in ui.open_groups.items() if tree.exists(k)}
    keep = [i for i in selected if tree.exists(i)]
    if keep:
        tree.selection_set(keep)
    tree.yview_moveto(top)

    strays_tree.delete(*strays_tree.get_children())
    for stray in snap.strays:
        strays_tree.insert(
            "", tk.END, iid="stray:%d" % stray.pid,
            values=(live.stray_text(stray), live.age_text(stray.started_at, now),
                    stray.pid),
            tags=("unsure",))
    keep = [i for i in strays_selected if strays_tree.exists(i)]
    if keep:
        strays_tree.selection_set(keep)
    ui.n_strays = len(snap.strays)
    _sync_strays(ui)


def _sync_strays(ui) -> None:
    """Show or hide the one-line strays notice and, if toggled on, the list."""
    if not ui.n_strays:
        ui.strays_bar.pack_forget()
        ui.strays_tree.pack_forget()
        return
    ui.strays_label.configure(text=live.strays_text(ui.n_strays))
    ui.strays_btn.configure(text="Hide" if ui.show_strays else "Show")
    ui.strays_bar.pack(fill=tk.X, pady=(4, 0))
    if ui.show_strays:
        ui.strays_tree.configure(height=min(ui.n_strays, 6))
        ui.strays_tree.pack(fill=tk.X, padx=(0, 0), pady=(2, 0))
    else:
        ui.strays_tree.pack_forget()


def _toggle_strays(ui) -> None:
    ui.show_strays = not ui.show_strays
    _sync_strays(ui)
