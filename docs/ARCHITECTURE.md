# TokenSave Manager — Architecture

## Purpose

A Windows GUI tool for managing tokensave MCP integrations across multiple projects.
It handles project discovery, index synchronisation, Claude Desktop project-switching,
scaffolding new projects with the standard Claude instruction template, and optionally
scaffolding a Nuitka build pipeline for projects that need to ship as standalone executables.

This project wraps **tokensave.exe** (a third-party binary that stays in root).
See `docs/ARCHITECTURE_TOKENSAVE.md` for how tokensave itself works.

---

## Repository Layout

```
Token Save Manager Source/
├── .github/
│   └── workflows/
│       ├── ci.yml                 Orchestrator — the `check` job (syntax + pyflakes)
│                                  plus the extension jobs, and it calls the suite
│                                  below. Doctor + Claude review stay local-only,
│                                  run via ChecksDialog.
│       ├── _test_suite.yml        Reusable test suite. `test-gate` runs on
│                                  pull_request and blocks; `test-postmerge` runs on
│                                  push to master. A green push run is NOT evidence
│                                  the PR is green — they are different jobs.
│       └── release-extension.yml  Publishes the VS Code extension.
├── manager-config.json            Machine-specific config (paths, search roots)  — gitignored
├── manager-config.example.json    Clean template with placeholder paths — committed
├── TOKENSAVE_GUIDE.md             Full tokensave CLI + MCP reference
├── BASIC_INSTRUCTIONS.md          Claude session instructions for this project
├── CHANGELOG.md                   Change history
├── build.ps1                      Nuitka compile pipeline — produces dist\ exes
├── build.bat                      Launcher for build.ps1 (bypasses execution policy)
│
├── src/                           Post-Round-4 layout: App + main() in app.py, every
│   │                              other concern in a subpackage (no monolith).
│   ├── cli_support.py              The contract every CLI command shares - exit
│   │                            codes, the envelope, Result, the resolvers.
│   │                            `_Prerequisite` lives here so there is exactly
│   │                            ONE class object to raise and catch.
│   ├── cli_test_commands.py        tests / test-run / test-gaps, with the RUN_*
│   │                            constants and parsers only they use.
│   ├── cli_release_command.py      release-guide: the Wizard's pre-flight / plan / post-build check as an
│   │                            envelope; exit 0 ready, 1 blocked, 4 not confirmed. Runs none of the planned commands.
│   ├── app.py                     Entry point — App(tk.Tk) + main(). Constructs the
│   │                              single ManagerConfig instance and passes it down to
│   │                              every controller/dialog. ~1,640 lines after v6
│   │                              daemon UI removal (~162 lines deleted: daemon
│   │                              indicator widget, 5-second polling loop, and
│   │                              5 daemon action methods).
│   ├── state.py                   ManagerConfig dataclass (runtime-mutable settings;
│   │                              read-only @property getters; mutated via
│   │                              raw.update() + save() + refresh_derived()).
│   │                              claude_cli_model property — defaults to
│   │                              "claude-haiku-4-5-20251001"; null-safe (JSON null
│   │                              returns default, not None).
│   ├── config_home.py             Where settings live (user-data folder in a build, repo root in a checkout),
│   │                              the old-config candidates, and the copy-verify-never-overwrite migration
│   │                              between them. Stdlib only; constants and the wrapper import it
│   ├── constants.py               Immutable constants: C palette, regex tables,
│   │                              CREATE_NO_WINDOW, _ANSI, _GIT_ENV_NO_PROMPT,
│   │                              paths (_BASE_DIR, _CONFIG_PATH, LOG_FILE).
│   ├── theme.py                   _Tooltip widget (Tk-coupled UI primitive) +
│   │                              bind_mousewheel(canvas) — <Enter>/<Leave>
│   │                              activate/deactivate pattern so multiple
│   │                              simultaneous scrollable regions never conflict.
│   ├── tokensave-wrapper.py       Claude Desktop auto-detection wrapper (~120 lines)
│   ├── agent.py                   LocalAgent loop for the 🤖 Ask tab — Stage 2
│   │                              read-only tool calling + Stage 3 write-tool dispatch
│   │                              via injected on_write_proposal bridge
│   ├── agent_tools.py             ToolSpec registry — 6 read-only tools + opt-in
│   │                              `write_file` via build_tools(with_write=True);
│   │                              write tools route through ProposalBridge per Stage 3
│   ├── precommit_review.py        Standalone entry point for the git pre-commit AI
│   │                              review hook — reads `git diff --cached`, dispatches
│   │                              to backend, parses severity, exits 0 (warn) or 1
│   │                              (block per threshold). Fail-open on every error.
│   ├── debug_drive.py             Scripts the RUNNING window: TOKENSAVE_MANAGER_DRIVE=
│   │                              <script.json> python src/app.py. Steps run on Tk's own
│   │                              timer inside the process — no cursor, no focus stealing;
│   │                              `shot` renders via PrintWindow so the window may sit
│   │                              behind anything. 8 steps: tab/dialog/click/scroll/shot/
│   │                              report/wait/quit. `report what=geometry` runs the visual
│   │                              oracle. Committed scripts live in scripts/drive/.
│   │                              Also `expect` / `expect_clean` / `log_report`: the run
│   │                              writes <script>.report.json and exits non-zero on failure.
│   │                              Lifecycle here; observation lives in helpers/drive_ledger.py.
│   │                              Runs beside a real Manager through scripts/drive/run_isolated.py
│   │                              (scratch config, no lock, no request poller, no tray).
│   │
│   ├── helpers/                  175 modules of pure / IO helpers — no UI deps.
│   │   ├── config.py              _load_config, _save_config, _migrate_config
│   │   ├── detection.py           _detect_git/_gh/_npm/_codegraph/_claude_cli,
│   │   │                          _root_path/_label, _version_lt
│   │   ├── runtime.py             log, _setup_logger, _acquire_instance_lock, _make_tray_icon
│   │   ├── geometry.py            Pure geometric predicates over laid-out UI — no Tk,
│   │   │                          no font measurement (that would make a test a claim
│   │   │                          about the machine it runs on). docs/VERIFICATION.md
│   │   ├── geometry_scan.py       Walks a real widget tree, measures it, reports the
│   │   │                          findings WITH the population measured — no widgets
│   │   │                          and no defects are the same empty list otherwise.
│   │   ├── project_discovery.py   find_projects(roots), get/set/clear_pinned, fmt_age
│   │   ├── project_sort.py        sort_projects / next_direction -- Projects-tab header-click order
│   │   ├── missing_projects.py    remember / find_missing / forget -- the "Not found" memory (known_projects)
│   │   ├── git.py                 _is_git_repo, _parse_git_status_v2, _format_git_status_cell,
│   │   │                          _find_tracked_but_ignored, _fetch_tags, _git_tag, _git_push_with_tags
│   │   ├── gitignore.py           _ensure_gitignore, _read/_write_gitignore_lines,
│   │   │                          _BASELINE_GITIGNORE, _GITIGNORE_TEMPLATES
│   │   ├── session_note.py        Stop hook recording a session's PROMPTS beside
│   │   │                          the repo it touched, so later drafts can say
│   │   │                          why. Project = git root of the declared cwd,
│   │   │                          never shell activity. Bounded head+tail read
│   │   │                          (transcripts reach 134 MB). Imports nothing
│   │   │                          that drafts - the arrow runs one way.
│   │   ├── session_context.py     Gathers what a person asked for in a window:
│   │   │                          session note first, transcripts as fallback,
│   │   │                          every fragment carrying its PROVENANCE so an
│   │   │                          authoritative prompt never blurs into heuristic
│   │   │                          prose. Window bounded by the last commit, with
│   │   │                          no-commits and unreadable named as their own
│   │   │                          states rather than defaulted to now. Cursor's chats are a
│   │   │                          second source (found by their recorded cwd), merged by time
│   │   │                          under ONE size budget; `PROSE_SOURCES` says whose words are
│   │   │                          the agent's, and the Manager's own composed prompts are dropped.
│   │   ├── shadow_links.py        generate/remove_shadow_links, update_gitignore_for_shadows,
│   │   │                          DEFAULT_SHADOW_EXT_MAP
│   │   ├── housekeeping.py        PURE detection for the Housekeeping surface:
│   │   │                          parse_stale_entries / classify_stale_entries /
│   │   │                          resolve_entry_source (reads global.db READ-ONLY;
│   │   │                          returns 'unknown' rather than guessing) +
│   │   │                          find_redundant_backups / revalidate_backup.
│   │   │                          No subprocess, no Tk.
│   │   ├── scaffold.py            _scaffold_git_hook + _AUTO_COMMIT_HELPER script body
│   │   ├── mcp.py                 _classify_mcp_entry, _apply_mcp_fix, _resolve_desktop_cfg_path,
│   │   │                          _wrapper_path, _canonical_mcp_entry, _is_claude_running,
│   │   │                          _MCP_CONFIGS, _MCP_CMD_CHECKERS
│   │   ├── llm.py                 _call_llm, _call_anthropic, _call_openai_compat,
│   │   │                          _iter_sse_events, _iter_json_lines, _is_auth_error
│   │   ├── commit_messages.py     _suggest_commit_message + 4 _strat_* strategies + sanitiser
│   │   │                          cluster + _pending_diff + _call_llm_for_commit_message
│   │   ├── release.py             _last_release_tag, _commits_since, _classify_commits_for_changelog,
│   │   │                          _bump_version, _suggest_bump_kind, _render_release_notes,
│   │   │                          _zip_dist, _release_basename, _fmt_size
│   │   │                          (Roadmap-2 P2: _patch_changelog removed; canonical
│   │   │                          implementation now lives in helpers/changelog_patch.py)
│   │   ├── savings.py             gain/cost/discover parsers + fetchers. Pure
│   │   │                          parse_* over a stdout string; fetch_* owns the
│   │   │                          subprocess. Every claim in its docstring is a
│   │   │                          recorded measurement, versioned: the cache-token
│   │   │                          fields and a range-scoped `tokens_saved` arrived
│   │   │                          in tokensave 7.11 (#472/#473), so the fields stay
│   │   │                          `int | None` — absent means "this binary did not
│   │   │                          say", never zero. `implied_usd_per_mtok` returns
│   │   │                          (rate, basis) as one value so a 7.10 figure and a
│   │   │                          7.11 one cannot render as the same statistic.
│   │   │                          All daemon functions removed in tokensave v6.0.0
│   │   │                          integration (daemon mode dropped upstream).
│   │   ├── pr_draft.py            generate_pr_draft — LLM-backed structured PR description
│   │   │                          (Summary / Technical / Threat Model / Verification)
│   │   ├── frozen_smoke.py        Run the BUILT exes and judge each layer apart: version resource of all
│   │   │                          three, CLI envelope from a foreign cwd (cli_version must match), GUI on
│   │   │                          scripts/drive/frozen-smoke.json judged on the drive report, then the CLI and
│   │   │                          GUI again CONFIGURED (real tokensave+git, the build's templates, an indexed
│   │   │                          scratch repo; scripts/drive/frozen-smoke-configured.json). Fail closed;
│   │   │                          scratch config so dist\ is never written. Launcher scripts/frozen_smoke.py
│   │   ├── release_zip.py         Versioned-folder release zip: .partial then promote, inventory check (incl.
│   │   │                          a config still clean, no logs/), smoke on an extracted copy in a path with
│   │   │                          a space, SHA256SUMS.txt. Launcher scripts/make_release_zip.py
│   │   ├── installer.py           Inno Setup build: find ISCC (never a bare name), quote /D defines, extract the
│   │   │                          VALIDATED release zip, compile packaging/tokensave-manager.iss from it, add the
│   │   │                          setup .exe to SHA256SUMS.txt. Launcher scripts/make_installer.py
│   │   ├── installer_drive.py     Really install / upgrade / uninstall a TEST build (own AppId + data folder), refuses
│   │   │                          if the real AppId is registered. Launcher scripts/drive_installer.py
│   │   ├── release_profile.py     Detect build system (Nuitka/PyInstaller rows), installer (Inno) and release profile
│   │   │                          (`ci_draft` | `local_build`) from marker files, with the evidence for each
│   │   ├── release_flow.py        `release-flow.json` config, `gather` pre-flight (ok/warn/fail/unknown) and the
│   │   │                          whitelisted tag plan behind `release-guide`. Runs nothing
│   │   ├── release_bump.py        The release's file edits: version everywhere it is written, changelog fold,
│   │   │                          the `## [x.y.z]` section and its summary
│   │   ├── release_run.py         `prepare` (temporary checkout) and `Shipper`: commit, PR, checks, merge, CI, tag,
│   │   │                          build, draft check. Resumable; only after approval; never publishes or forces
│   │   ├── release_postcheck.py   `verify_draft` (workflow run, draft, tag commit, assets, SHA256SUMS) + manual checklist
│   │   ├── release_starters.py    Opt-in release starters (templates/release/*.tmpl): explicit STARTERS
│   │   │                          inventory, <<TOKEN>> catalogue with defaults, fail-closed render, per-kind
│   │   │                          checks (Python compiles; workflow draft-only + SHA-pinned + no expression in
│   │   │                          run:), adopt() that never overwrites. Launcher scripts/adopt_release.py
│   │   ├── changelog_fragments.py Changelog fragments (changelog.d/): new / check / preview / build;
│   │   │                          fold per-category bullets into [Unreleased], recover from a
│   │   │                          half-finished delete. Stdlib only; launcher scripts/changelog.py
│   │   ├── readme_fragments.py    README fragments (readme.d/): the changelog-fragment design for README.md.
│   │   │                          A fragment's first line names a `<!-- help:KEY -->` section, the body is
│   │   │                          appended to the END of it (before the first `---` followed by an anchor,
│   │   │                          a heading or EOF). new / targets / check / preview / build; validates
│   │   │                          everything first, writes before deleting, keeps CRLF. Stdlib only;
│   │   │                          launcher scripts/readme_fragments.py
│   │   ├── changelog_patch.py     insert_changelog_release (versioned release patcher);
│   │   │                          update_unreleased (replaces [Unreleased] body, EOF-safe);
│   │   │                          read_unreleased / read_unreleased_from_text (returns
│   │   │                          current [Unreleased] body for LLM integration);
│   │   │                          _compute_insert_unreleased_bullets(text, bullets) PURE
│   │   │                          → (new_text, ok, msg) — Phase 2.1 mirror-contract helper;
│   │   │                          read_section_bullets. All atomic via .tmp + os.replace.
│   │   │                          Wired into ReleaseWizard P2 + DocDrafterDialog.
│   │   ├── agent_cli.py           Agent-CLI registry — one capability table (Claude Code,
│   │   │                          Cursor Agent), three runners, and the Windows
│   │   │                          command-line budgets for argv-transport agents.
│   │   │                          New agent = one table row, never a new literal.
│   │   ├── mcp_pyscope.py         PyScope's user-scoped MCP entry + the two-state
│   │   │                          reconciler. MCP presence and project registration
│   │   │                          are separate answers; binding is best-effort, not
│   │   │                          a transaction, and the verdict comes from a
│   │   │                          post-read rather than from return codes
│   │   ├── pyscope.py             PyScope integration client. ONE `_run` subprocess
│   │   │                          boundary; read-only surface plus the single
│   │   │                          mutating register(). Configured / executable /
│   │   │                          healthy are three answers, never inferred from
│   │   │                          one another — read APIs collapse a failure to
│   │   │                          None, status() keeps the reason
│   │   ├── claude_cli.py          Thin compatibility shim over agent_cli — unchanged
│   │   │                          signatures for ~12 existing call sites
│   │   ├── agent_rules.py         AGENTS.md + .cursor/rules/*.mdc writers. Marked-block
│   │   │                          managed; Cursor cannot follow CLAUDE.md's @include,
│   │   │                          so the baseline is INLINED into AGENTS.md (once; the .mdc points at it)
│   │   ├── handoff_setup.py       Opt a project in/out of handoff for the Manager's windows; the one
│   │   │                          definition of the command a rule names (shared with the CLI)
│   │   ├── cursor_user_rules.py   Compiles Agent Policy into one Cursor User Rule card
│   │   │                          (`TokenSave git policy`). Upserts a local JSON store when
│   │   │                          TOKENSAVE_CURSOR_USER_RULES points at one; otherwise skip +
│   │   │                          paste. Never writes Cursor.exe or state.vscdb.
│   │   ├── cursor_hooks.py        The Cursor `sessionEnd` hook entry + generated script. The edit to
│   │   │                          ~/.cursor/hooks.json is a pure plan shown as a diff first; backup before
│   │   │                          write, a file that does not parse is refused, others' hooks preserved
│   │   ├── cursor_hooks_repair.py Finds tokensave hooks in ~/.cursor/hooks.json whose spaced exe path is
│   │   │                          unquoted (`tokensave install` rewrites them every upgrade) and quotes them as
│   │   │                          `& "exe" args`: diff first, verified backup, EACH command is run, file restored on any failure
│   │   ├── handoff_rules.py       The git-ignored `CLAUDE.local.md` block that tells an agent the
│   │   │                          publish command (machine paths, so never committed). Ignored via
│   │   │                          .git/info/exclude BEFORE it is written; a tracked file is refused
│   │   ├── memory_snapshot.py     A one-time, git-ignored copy of Claude's memory INDEX as a Cursor rule
│   │   │                          (`.cursor/rules/claude-memory.mdc`); a snapshot, never a link, never the notes.
│   │   │                          `survey`/`stale`/`missing`/`refresh` say which are out of date across projects
│   │   ├── handoff_ledger.py      handoff.jsonl in the git COMMON dir (shared by every worktree,
│   │   │                          untrackable); `.tokensave/` only outside a repo. Append-only, content-hash ids,
│   │   │                          locked append, bounded + trimmed, bad lines counted, agent
│   │   │                          claims kept apart from git-observed facts, secrets masked
│   │   ├── handoff_memory.py      Ledger decisions -> tokensave `record_decision`, a DERIVED index.
│   │   │                          No state file: each decision is tagged `handoff:<id>` and checked
│   │   │                          against the memory itself, so a retry resumes, never duplicates;
│   │   │                          a failed lookup is `pending`, never "nothing there"
│   │   ├── cursor_ide.py          Open a folder in the Cursor APP (Cursor.exe directly, never
│   │   │                          the cmd shim: its quoting breaks on spaced paths)
│   │   ├── orchestration_task.py  Delegated agent tasks (docs/ORCHESTRATION.md): the durable record
│   │   │                          (one JSON per task, in the git common dir) and its lifecycle. Illegal
│   │   │                          moves are errors; `lost` is proven, never guessed (pid + start time)
│   │   ├── orchestration_limits.py The launch limits as pure checks; a refusal names its limit,
│   │   │                          unmeasurable disk is not enough room, a bad value keeps its default
│   │   ├── orchestration_worktree.py Preflight (tracked changes refused), create, index, give the agent
│   │   │                          tokensave, MEASURE the diff with git, discard (branch kept)
│   │   ├── orchestration_run.py   Launch, watch, cancel (whole process tree), read the agent's
│   │   │                          structured output. Blocking: belongs on a worker thread, never touches Tk
│   │   ├── agent_integration.py   Is the Claude/Cursor setup still standing? Free, three-valued
│   │   │                          checks (+ UNKNOWN): CLI versions vs the dated VERIFIED table, routing,
│   │   │                          tokensave hooks in ~/.claude/settings.json, the Cursor hook. Never repairs
│   │   ├── claude_pretooluse.py   After tokensave doctor rewrites Claude PreToolUse to command+args
│   │   │                          (Cursor drops args), put one quoted command string back. Cursor CLI
│   │   │                          configured only; Stop / UserPromptSubmit stay as args. Backup first.
│   │   ├── agent_presets.py       Named combinations of the integration switches. A diff shown first,
│   │   │                          detection DERIVED (never stored), never reaches outside the Manager's config
│   │   ├── session_groups.py      The History list's filters and grouping, no Tk: project_of (stable
│   │   │                          repository-root identity, worktrees by their .git file, never by
│   │   │                          folder name), build_plan (agent/project filter, flat or grouped),
│   │   │                          apply_plan (rebuild only when the structure changed; keeps open
│   │   │                          groups, selection and scroll), summary (what is shown, the scan cap)
│   │   ├── claude_app.py          Open a new Claude Code session in the Claude DESKTOP app from the
│   │   │                          documented `claude://code/new?folder=&q=` link: every value
│   │   │                          encoded alone, an absolute folder required, a message over 2000
│   │   │                          characters refused (the link carries an instruction, never a
│   │   │                          brief), the protocol handler checked in the registry, and
│   │   │                          `open_url` reporting only that the OS ACCEPTED the link
│   │   ├── handoff_digest.py      The deep brief for a Cursor session: streams the whole
│   │   │                          transcript once (bounded; a bad record is skipped and counted),
│   │   │                          keeps every prompt with its turn's outcome, the agent-recorded
│   │   │                          plans/checkpoints/questions, files and shell commands as
│   │   │                          ATTEMPTS cross-checked with git per checkout, and how the last
│   │   │                          turn ended. 60 KiB hard cap enforced per section; every
│   │   │                          omission reported. Also builds the redacted conversation file.
│   │   ├── agent_handoff.py       Claude <-> Cursor session -> brief for the other agent
│   │   │                          ("Continue in Cursor / Claude"). Three kinds of statement kept apart: what the
│   │   │                          person said, what Claude said (a claim), what git reports
│   │   │                          now. Strips harness text, masks secrets best-effort, writes
│   │   │                          .tokensave/handoffs/<id>.md, launches via agent_cli.spawn
│   │   ├── cursor_models.py       `agent --list-models` -> catalogue. Four states (ok /
│   │   │                          unavailable / needs_login / failed), never an empty list for
│   │   │                          a fault; membership is three-valued; listed != allowed by plan
│   │   ├── mcp_cursor.py          .cursor/mcp.json (project + global). Five binding
│   │   │                          states; malformed never collapses into absent. No
│   │   │                          trust gate — Cursor has no equivalent
│   │   ├── cursor_daemon.py       Cursor's agent host store (~/.grok): each chat's title and
│   │   │                          folder, and which were written recently (no per-chat
│   │   │                          process exists, so never "running")
│   │   ├── cursor_transcript.py   Bounded reads of Cursor agent transcripts
│   │   │                          (under ~/.grok and ~/.cursor): lists them
│   │   │                          without opening, reads a capped head for the first
│   │   │                          prompt. The low-level layer shared by discovery and
│   │   │                          (next) the handoff digest; imports no UI or session code.
│   │   ├── cursor_tasks.py        Cursor chat sessions for the Tasks tab: meta.json (terminal
│   │   │                          agent) merged by id with the desktop app's transcripts,
│   │   │                          whose folder is RESOLVED (matched / project_only /
│   │   │                          unmatched / ambiguous), never decoded. Never store.db; bounded + symlink-safe
│   │   │                          with ""outer"" multi-quote fix + \r\n strip (TTY safety).
│   │   │                          call_claude_cli_print(model="", cwd=None) — non-interactive
│   │   │                          --print path; model="" omits --model flag; cwd=~ isolates
│   │   │                          from project CLAUDE.md (prevents "assistant mode" on small
│   │   │                          models). Stderr logged on non-zero exit (sys.stderr guard).
│   │   ├── ci_workflow.py         generate_github_workflow — writes
│   │   │                          .github/workflows/quality-checks.yml from the
│   │   │                          dialog's checks_enabled dict. Omits doctor/Claude
│   │   │                          steps (CI-incompatible). Idempotent re-generate.
│   │   ├── git_hooks_env.py       Where git will ACTUALLY look for a hook, and who
│   │   │                          owns it. `core.hooksPath` REPLACES the hooks
│   │   │                          directory rather than adding to it, and a linked
│   │   │                          worktree's `.git` is a file — so joining
│   │   │                          `.git/hooks` onto a project path is wrong in two
│   │   │                          ways that both fail silently. Asks git
│   │   │                          (`rev-parse --git-path hooks`) instead. Ownership
│   │   │                          compares resolved paths and exact markers, never a
│   │   │                          substring: the Manager's own marker contains the
│   │   │                          word TOKENSAVE.
│   │   ├── precommit_hook.py      install/remove/detect git pre-commit AI review hook
│   │   │                          + the review runner (run_review, parse_severity_summary,
│   │   │                          severity_blocks_commit, backend dispatch for
│   │   │                          "auto"/"claude_cli"/"llm"). Roadmap-2 P5b.
│   │   ├── prepush_hook.py        install/remove/detect git pre-push quality-check
│   │   │                          hook. Mirrors precommit_hook.py shape. Hook script
│   │   │                          passes project_path as argv[1] to prepush_runner.py.
│   │   │                          _HOOK_MARKER distinct from pre-commit marker.
│   │   ├── quality_checks.py      run_syntax_check / run_pyflakes_check — pure
│   │   │                          subprocess helpers with no Tk dependency. Shared
│   │   │                          between checks_dialog.py (UI) and prepush_runner.py
│   │   │                          (headless hook context).
│   │   ├── refactor_scout.py      Pure-function SQL analytics against .tokensave/tokensave.db.
│   │   │                          Finding @dataclass (stable md5 ID, kind, file, symbol,
│   │   │                          line, message, evidence). Four _scout_* query functions:
│   │   │                          complexity (CC>10), god_class (>40 methods), god_file
│   │   │                          (>1500 lines), dead_code (no incoming call edges, filtered
│   │   │                          by conservative entry-point allowlist). run_scout() returns
│   │   │                          (findings_by_kind, suppressed_count). Roadmap-3 P6.
│   │   ├── tray_manager.py        TrayManager — 5 cohesive tray methods extracted from
│   │   │                          App (Roadmap-6 W5). Owns pystray setup, hide/show, icon,
│   │   │                          quit callback. App.__init__ holds a single instance.
│   │   ├── doc_drafter.py         LLM-backed documentation draft helpers. Key exports:
│   │   │                          build_changelog_prompt, build_readme_prompt,
│   │   │                          dispatch_llm (routes claude_cli vs _call_llm),
│   │   │                          resolve_commit_range (4 modes: since_last_doc /
│   │   │                          since_last_commit / since_last_tag / custom),
│   │   │                          changed_file_paths. Roadmap-6 Tier B.
│   │   ├── read_nudge.py          Post-read advisory hook. Renders + installs the
│   │   │                          PostToolUse:Read|Bash|PowerShell hook that tells Claude
│   │   │                          tokensave_read can serve an indexed file, after a
│   │   │                          whole-file Read, or (PAGED, v2) on the second Read
│   │   │                          slice of one file; v3 adds shell paging (sed -n / head /
│   │   │                          tail, and a large cat) with the parser living in the hook.
│   │   │                          Emits additionalContext ONLY -- never a permission key,
│   │   │                          since `allow` would skip the permission prompt. Owns ONE
│   │   │                          entry structurally (marker + body hash), so a foreign Read
│   │   │                          hook is never claimed. installed_state() is five-valued and
│   │   │                          names WHICH half drifted. The predicate is importable, so
│   │   │                          scripts/measure_tokensave_adherence.py shares it verbatim;
│   │   │                          that script reports every read population by phase
│   │   │                          (before/after the first project Edit), never a ratio.
│   │   ├── readme_patch.py        README highlights sub-section splicer (append-only,
│   │   │                          Roadmap-6 Phase 2.1 shape). Key exports:
│   │   │                          read_highlights(path), read_highlights_from_text(text),
│   │   │                          _compute_insert_readme_highlights_subsection(text, header, bullets)
│   │   │                          → (new_text, ok, msg) PURE; insert_readme_highlights_subsection
│   │   │                          → IO wrapper; _find_block_bounds + _BOUNDARY_RE anchor detection.
│   │   ├── doc_types.py           Roadmap-7 Theme A. `DocType` frozen dataclass:
│   │   │                          key/label/target_filename/build_prompt/compute_apply/
│   │   │                          read_existing/parse_draft/tokensave_recipe/codegraph_recipe/
│   │   │                          gen_params/examples. Registry seeds 7 DocTypes
│   │   │                          (changelog/readme/architecture/roadmap/memory/
│   │   │                          tokensave_guide/docs_generic). All `build_*_prompt`
│   │   │                          functions return `PromptBuildResult(system, user,
│   │   │                          aligned, warnings)` immutable dataclass (v4).
│   │   ├── architecture_patch.py  Roadmap-7 anchor-based section update patcher for
│   │   │                          `docs/ARCHITECTURE.md`. Pure `_compute_*` + IO wrapper.
│   │   ├── roadmap_patch.py       Roadmap-7 patcher for `docs/ROADMAP.md`. Used by both
│   │   │                          Theme A roadmap DocType and the deferred Theme E
│   │   │                          Roadmap Manager dialog.
│   │   ├── roadmap_parser.py      Tokenises `docs/ROADMAP.md` into typed sections.
│   │   ├── roadmap_audit.py       Cross-references parsed ROADMAP entries against
│   │   │                          git log + tokensave_diff_context for stale/promotable
│   │   │                          detection. Deferred to Roadmap-8 dialog wiring.
│   │   ├── memory_patch.py        Roadmap-7 patcher for CCD memory files
│   │   │                          (`memory/<slug>.md`). Preserves YAML frontmatter.
│   │   ├── generic_doc_patch.py   Roadmap-7 generic `docs/*.md` patcher with `## Anchor`
│   │   │                          detection. v4 alignment-aware: refuses if the candidate
│   │   │                          sections don't reach the alignment threshold (≥ 2
│   │   │                          weighted points; tiered scoring per v4.1 Revision C).
│   │   ├── help_docs.py         The help corpus: topics keyed by <!-- help:key -->; reads the disk in a
│   │   │                        checkout and a compiled-in bundle (encode/decode, digest) in a build,
│   │   │                        never both; corpus_report/verdict for the frozen smoke
│   │   │                        anchors in the shipped markdown. Python owns WHICH
│   │   │                        documents; markdown owns WHAT TOPICS.
│   │   ├── markdown_tk.py       Pure markdown subset -> (text, tag) spans for the
│   │   │                        Help Text widget. Deliberately not a parser.
│   │   ├── markdown_html.py     The same subset compiled to ONE self-contained read-only HTML page
│   │   │                        (inline CSS, no script/image/request, CSP meta, escaped text, links
│   │   │                        resolved or reported dead). Word-for-word parity with markdown_tk is a test
│   │   ├── doc_grounding.py       v4 cascade Theme B1. `build_grounding_block` shells out
│   │   │                          to `tokensave tool context/search`; `build_codegraph_block`
│   │   │                          (v4.1) does the same for codegraph (incl. `codegraph
│   │   │                          affected --stdin` for roadmap recipe);
│   │   │                          `build_combined_grounding` (v4.4 dedup-FIRST-then-truncate)
│   │   │                          merges both with per-source cap.
│   │   │                          `_codegraph_index_health` returns
│   │   │                          missing/broken/stale/healthy. Stale tolerance 200s.
│   │   ├── codegraph_freshness.py v4.3 codegraph freshness UX module. `ensure_fresh()`
│   │   │                          blocking pre-grounding sync; `kick_autosync()` two-layer
│   │   │                          debounced background sync on project select (per-project
│   │   │                          30s + single-worker ThreadPoolExecutor); `maybe_prompt_reindex()`
│   │   │                          once-per-session "broken index" dialog.
│   │   ├── install_codegraph.py   v4.8 npm-driven codegraph lifecycle:
│   │   │                          install_codegraph / update_codegraph (@latest form
│   │   │                          for Windows reliability) / uninstall_codegraph;
│   │   │                          codegraph_version; detect_codegraph_after_install
│   │   │                          3-step PATH-fallback chain (shutil.which → `npm
│   │   │                          prefix -g` probe → APPDATA\\npm probe) — G-B fix.
│   │   │                          All callsites take npm_exe as resolved absolute path
│   │   │                          (G-A: never bare "npm" on Windows where it's a .cmd).
│   │   ├── install_tokensave.py   v4.8 GitHub-releases-driven tokensave install:
│   │   │                          latest_tokensave_release with HTTP-403 rate-limit
│   │   │                          detection (G-E); download_tokensave_zip with
│   │   │                          PK\\x03\\x04 magic-byte verification (G-E DiD);
│   │   │                          extract_tokensave_zip with Zip-Slip guards (G-C —
│   │   │                          manual namelist() walk + abspath validation, reject
│   │   │                          first violation); manager_install_dir at
│   │   │                          %LOCALAPPDATA%\\TokenSaveManager\\bin\\;
│   │   │                          is_manager_installed via os.path.commonpath.
│   │   ├── smoke_runner.py        v4.9/v4.12/v4.13 pytest runner helpers.
│   │   │                          `run_smoke_tests` (sync) parses X/Y from the
│   │   │                          summary line. **v4.13 V-E**: `run_pytest_in_background`
│   │   │                          spawns pytest in a daemon thread and returns a
│   │   │                          `PytestRun` handle whose `.cancel()` terminates
│   │   │                          the subprocess (5s grace before SIGKILL) — used
│   │   │                          by Test Manager's 🛑 Stop button. Hook helpers:
│   │   │                          `install_pre_commit_hook` / `uninstall_pre_commit_hook`
│   │   │                          / `is_hook_installed` manage .git/hooks/pre-commit
│   │   │                          via the `# TokenSaveManager-smoke-hook` marker.
│   │   ├── test_discovery.py      v4.13 pure helpers for Test Manager. `list_test_files`
│   │   │                          (V-C: counts both module-level and class-indented
│   │   │                          `def test_*` via ast.FunctionDef walk),
│   │   │                          `scan_coverage_gaps` (filename heuristic source→test
│   │   │                          mapping), `detect_stale_tests` (V-D: top-level imports
│   │   │                          only — `ast.iter_child_nodes(tree)`, NOT `ast.walk()`
│   │   │                          — so TYPE_CHECKING / function-scoped / try-guarded
│   │   │                          imports never false-flag), `load/save_last_run_results`,
│   │   │                          `load/save_stale_allowlist` (V-B: cache lives in
│   │   │                          `.tokensave-manager/`, NOT `.tokensave/`).
│   │   ├── test_scaffold.py       v4.13 template renderer for Test Manager Tab 4.
│   │   │                          Four embedded multi-line string templates:
│   │   │                          `pure_helper` / `subprocess_helper` (with G-E
│   │   │                          import-site mock pattern) / `dialog_tk` (with
│   │   │                          @mark.tk + tk_root/mock_config fixtures) / `blank`.
│   │   │                          `generate_test_file` refuses to overwrite existing
│   │   │                          test files. `preview_test_file` returns the rendered
│   │   │                          content for live UI previews.
│   │   ├── pr_checklist.py        v4.13 Sync PR Checklist integration. `get_open_pr`
│   │   │                          via `gh pr view --json number,body,title`. **V-A**:
│   │   │                          `update_pr_body` uses `gh api ... -X PATCH --input -`
│   │   │                          (stdin-piped JSON) — NOT `-f body=...` which
│   │   │                          URL-encodes and mangles markdown specials.
│   │   │                          `sync_checklist_section` re-renders only the
│   │   │                          `### Automated` subsection inside a manager-marked
│   │   │                          `## Testing checklist` block; refuses to touch
│   │   │                          hand-written PRs without the marker comment.
│   │   ├── git_scrub.py           v4.5 privacy feature. Pure helpers for the "Scrub from
│   │   │                          History" dialog: `has_filter_repo` detection,
│   │   │                          `install_filter_repo` (pip install --user),
│   │   │                          `is_tracked_in_head` / `working_tree_clean`,
│   │   │                          `list_affected_commits`, `build_backup_branch_name` +
│   │   │                          `create_backup_branch`, `untrack_and_commit`,
│   │   │                          `run_scrub` (filter-repo --force with safety-net
│   │   │                          rationale documented inline). BFG documented as
│   │   │                          manual alternative. v4.10: `get_remote_url` snapshots
│   │   │                          origin URL before filter-repo removes it;
│   │   │                          `restore_remote_if_missing` re-adds origin
│   │   │                          automatically after the scrub; `preflight` dict now
│   │   │                          includes `remote_url` so the dialog has it even if
│   │   │                          the user-initiated scrub already cleared the remote.
│   │   ├── doc_drafter.py         LLM-backed documentation draft helpers (Roadmap-6 +
│   │                              cascade v3-v4.4 hardening). Key exports:
│   │                              `build_*_prompt` (all return `PromptBuildResult`);
│   │                              `dispatch_llm` (routes claude_cli vs _call_llm;
│   │                              v4 timeout 180→300s; v4.1 backend_hint plumbing for
│   │                              local-model body-budget reduction); `resolve_commit_range`
│   │                              (4 modes); `_select_candidate_sections` (v4.1 tiered
│   │                              scoring path×2 / scope×2 / subject×1; v4.4 G3
│   │                              saturating-cap on subject body hits); `_looks_truncated`
│   │                              (v4.4 G1 structural-markup regex restricted to
│   │                              `[`()\[\]/=<>{}|&*]` + snake_case + dotted identifiers);
│   │                              `_merge_wrapped_bullets` preprocessing (v4.1 Revision B
│   │                              for qwen2.5-coder wrap-aggressive output).
│   │   ├── mcp_paths.py           Where MCP config lives, and the primitives every
│   │   │                          other mcp_* module builds on.
│   │   ├── mcp_classify.py        What an MCP entry is, what is wrong with it, and
│   │   │                          how to repair it.
│   │   ├── mcp_approval.py        Whether a project's .mcp.json has actually been
│   │   │                          approved — distinct from whether it exists.
│   │   ├── instruction_policy.py The six agent-policy toggles as one frozen,
│   │   │                          validated model. Only agent_may_commit and
│   │   │                          agent_may_push render into the baseline; push
│   │   │                          requires commit. Versioned migration persists
│   │   │                          absent keys so silence is recorded once.
│   │   ├── baseline_copy.py       A project's committed copy of the baseline:
│   │   │                          strict header, one LF-normalised sha, and a
│   │   │                          write policy that only replaces absent or
│   │   │                          outdated copies.
│   │   ├── ignore_alignment.py    Manager-written instruction companions follow
│   │   │                          their referrer's git visibility. Git answers;
│   │   │                          only .gitignore is ever written.
│   │   ├── instructions_posture.py Does a project's instruction chain RESOLVE,
│   │   │                          and will Claude Code LOAD it (delivery)?
│   │   │                          carriage is what the files DECLARE, reach is what
│   │   │                          the chain arrives at. Bounded include walk.
│   │   ├── instructions_wiring.py The ONE writer. Copies the baseline into the
│   │   │                          project, then repoints the include; never
│   │   │                          deletes authored prose.
│   │   ├── instructions_migrate.py Folds BASIC_INSTRUCTIONS.md into CLAUDE.md at the
│   │   │                          line that included it (a splice, same text same
│   │   │                          order). Never deletes, never pastes the untouched
│   │   │                          template, compare-and-apply on both files.
│   │   ├── instructions_split.py  Moves a lesson log out of the always-loaded
│   │   │                          file. Reports the repo population keyed to the
│   │   │                          filename it is about to empty.
│   │   ├── isolated_run.py        When a driven run may sit beside a real Manager: the
│   │   │                          drive variable AND a config override that is not the
│   │   │                          install's own file. Proven, never requested; either
│   │   │                          alone keeps the single-instance lock.
│   │   ├── install_identity.py    Where am I (FIRST_RUN/SAME/MOVED) and who owns
│   │   │                          the fleet (HERE/ELSEWHERE/SPLIT/UNOWNED). Two
│   │   │                          questions, never conflated.
│   │   ├── headless_analyzers.py  One capability table for ruff / pyright /
│   │   │                          markdownlint. Four availability states; FAILED is
│   │   │                          never a pass.
│   │   ├── managed_copy.py        The ONE safety implementation behind every
│   │   │                          Manager-written copy: sha-headed with the SOURCE
│   │   │                          named (identical bodies stay distinct), per-artifact
│   │   │                          states, compare-and-apply, never overwrites an edit.
│   │   ├── lessons_delivery.py    The explicit inventory of shared gotchas delivered to
│   │   │                          docs/gotchas/; per-artifact facts and outcomes, never
│   │   │                          a transaction, never a delete. Imports managed_copy only.
│   │   ├── drive_ledger.py        What a driven run SAW, kept rather than printed:
│   │   │                          fail-open hooks on logging / Tk callbacks / warnings /
│   │   │                          sys+threading excepthook, conditionally restored
│   │   │                          (drift is recorded, never clobbered); startup vs drive
│   │   │                          phases; expectations; one-shot finalize + atomic report.
│   │   │                          Imports no Tk, App or config.
│   │   ├── app_template.py        Copies templates/app/ (data folder, file log,
│   │   │                          test isolation) into a NEW project, once
│   │   ├── drive_template.py      Copies templates/drive/ into a NEW project's
│   │   │                          drive_template/, once, never overwriting. Not a
│   │   │                          managed copy: a person edits it afterwards.
│   │   ├── sandbox_template.py    Copies templates/sandbox/ (the Windows Sandbox GUI
│   │   │                          driver kit) into a NEW project at the kit's own relative
│   │   │                          paths, byte-exact, once; writes sandbox-project.json.
│   │   ├── sandbox_check.py       Doctor: is Windows Sandbox usable (wsb, build, feature
│   │   │                          file)? BLOCKED is a posture, never a violation.
│   │   ├── manager_changes.py     Which Manager writes are provably OURS (ownership from
│   │   │                          recorded evidence + current git state, never path
│   │   │                          patterns) and the data table of commit subjects.
│   │   ├── batch_commit.py        Evidence capture, re-inspection, and the staging
│   │   │                          protocol (add proven files, pathspec commit, undo only
│   │   │                          what the batch added, read the result back).
│   │   ├── install_analyzers.py   How an analyzer is OBTAINED (npm / uv), kept
│   │   │                          apart from how it is run.
│   │   ├── observations.py        Diagnostics the Manager RECEIVES already
│   │   │                          rendered. Populations are never summed.
│   │   ├── mcp_posture.py         What all the wiring adds up to. `tier` is what a
│   │   │                          project's OWN config declares; `service` is how it
│   │   │                          is actually served, derived from tier + whether a
│   │   │                          machine-wide fallback exists. `independent` and
│   │   │                          `covered` are orthogonal verdicts, three-valued.
│   │   │                          `classify_posture` is PURE and consumes
│   │   │                          already-classified facts — never a config dict.
│   │   ├── mcp_setup.py           Turns a Posture into SetupSteps. Writes nothing;
│   │   │                          every step routes to the writer that owns it.
│   │   │                          Steps sharing a `group` are ALTERNATIVES.
│   │   ├── mcp_scope.py           Which scope wins, and whether Claude Code is live
│   │   │                          to care. Trust is granted, never assumed: a folder
│   │   │                          with no record is one it will ask about.
│   │   ├── mcp_shadow.py          Is Claude Desktop's global tokensave server
│   │   │                          shadowing *this* project's entry?
│   │   ├── mcp_desktop.py         Retire the `tokensave` entry Claude Desktop
│   │   │                          defines globally.
│   │   ├── mcp_projects.py        Project keys in ~/.claude.json — normalising,
│   │   │                          matching, deduplicating. Forward-slash spellings
│   │   │                          are the ones Claude Code writes.
│   │   ├── mcp_agents.py          Per-agent wiring tables for codegraph and tokensave.
│   │   ├── index_provenance.py    Which tokensave BUILT this graph, when known.
│   │   │                          `last_indexed_version` is not it (advanced on
│   │   │                          minor upgrades without a reindex). Records
│   │   │                          {version, full_sync_at, db} after a Manager-run
│   │   │                          full index; CURRENT / BUILT_BY_OLDER / UNKNOWN.
│   │   │                          Never infers from timestamps or exe mtime.
│   │   ├── index_scope.py         Tracked `vendor/` code the graph's `exclude` hides
│   │   │                          (Doctor "Index scope"). `tokensave init` seeds
│   │   │                          `**/vendor/**`; a project that OWNS that folder is
│   │   │                          invisible to every graph query. Pattern semantics
│   │   │                          measured on 7.12.1: anchored to root unless `**/`,
│   │   │                          `include` does not override. Unlisted pattern shapes
│   │   │                          are NOT EVALUATED, never "does not hide". Reports
│   │   │                          the population; never says the exclusion is wrong.
│   │   ├── stray_checkouts.py     Extra working copies of a project that nothing
│   │   │                          tracks (Doctor "Extra checkouts"). Registered
│   │   │                          worktrees outside `.claude/worktrees` and
│   │   │                          `<drive>:\_scratch`, plus unexplained scratch
│   │   │                          entries. Own `git worktree list` call so a git
│   │   │                          failure is UNKNOWN, not "none". Cannot see plain
│   │   │                          copies or clones, and says so. No size (du on a
│   │   │                          drive-root worktree with a .venv took >2 min).
│   │   ├── graph_trust.py         How much of tokensave's call graph can be believed,
│   │   │                          and *where the index is*. Four trust states, because
│   │   │                          'could not look' and 'looked and found nothing' are
│   │   │                          different answers. db_path_for resolves the
│   │   │                          checked-out branch (branch-meta.json, .git/HEAD read
│   │   │                          directly — this module promises no subprocess);
│   │   │                          index_state separates absent / unopenable / schema
│   │   │                          drift / present, because only *absent* may be
│   │   │                          initialised over. Pure: no Tk, mode=ro reads.
│   │   ├── sync_service.py        The one implementation of 'sync this project' —
│   │   │                          and of 'init this project'. sync_argv / init_argv
│   │   │                          are single sources of truth so a GUI-invoked and a
│   │   │                          CLI-invoked command cannot drift; run_sync/run_init
│   │   │                          report a missing executable as a *result*, never an
│   │   │                          exception. No Tk: the headless CLI imports this.
│   │   ├── tokensave_versions.py  Which tokensave versions the Manager OBSERVED and
│   │   │                          which releases lie in (from, to]. observe() records
│   │   │                          last-seen + the latest upward transition (never
│   │   │                          called an "upgrade"); span_for() is RECORDED /
│   │   │                          OVERRIDDEN / STALE / UNKNOWN, and a damaged record
│   │   │                          is UNKNOWN, never reseeded. Pure; applied on the Tk
│   │   │                          main thread because cfg.save() is unsynchronised.
│   │   ├── tokensave_rules.py     Is ~/.claude/rules/tokensave.md what the installed
│   │   │                          tokensave writes? Generates via an isolated
│   │   │                          `install --local`, guards the real state it cannot
│   │   │                          isolate, compares as upstream does, refreshes only
│   │   │                          a previewed, recognisable file, with a backup.
│   │   ├── tokensave_config.py    Read tokensave's per-project config — currently the
│   │   │                          `strict_tree` switch.
│   │   ├── tokensave_daemon.py    Find running `tokensave serve` processes, and say
│   │   │                          honestly how confident we are about which project
│   │   │                          each one serves.
│   │   ├── live_sessions.py       Which Claude Code sessions run NOW (process table, not
│   │   │                          transcripts) and the state of the tokensave server under
│   │   │                          each: parent PID + --resume id; failure never reads as none.
│   │   ├── mcp_runtime_rows.py    Running tokensave servers + CodeGraph daemons as
│   │   │                          display rows for the Tasks tab's MCP view; one
│   │   │                          status per source, never summed, failed != none.
│   │   ├── project_rename.py      Rename a project folder as a coordinated migration,
│   │   │                          not an atomic OS rename: gathers independent hazard
│   │   │                          facts (attributed tokensave servers, a locked/nested
│   │   │                          git worktree, session-transcript evidence, the
│   │   │                          Manager's own CWD), moves the directory (or runs
│   │   │                          `git worktree move`/`repair` for a linked worktree),
│   │   │                          and repoints manager-config.json's path-keyed fields
│   │   │                          plus ~/.claude.json's project key (non-clobbering
│   │   │                          merge, re-verified after writing).
│   │   ├── codegraph_daemon.py    List + stop running CodeGraph MCP daemons.
│   │   │                          Fail-open: any subprocess or parse problem yields
│   │   │                          [] rather than a wrong answer.
│   │   ├── doctor_service.py      Running `tokensave doctor` and reading it back.
│   │   ├── path_setup.py          Is `tokensave` resolvable as a bare command?
│   │   ├── doc_drafter_prompts.py System prompts + prompt builders for every doc type.
│   │   ├── doc_drafter_dispatch.py LLM dispatch — Claude CLI / _call_llm / agentic
│   │   │                          loop routing.
│   │   ├── doc_drafter_filters.py Draft quality filters, bullet parsing, parse_draft.
│   │   ├── doc_drafter_apply.py   compute_apply (pure) + io_apply (write) per doc
│   │   │                          type. The split is the testable seam.
│   │   ├── doc_drafter_git.py     Commit-range resolution + git plumbing for the
│   │   │                          doc drafter.
│   │   ├── pytest_report.py       What a pytest run actually did, per test. parse_run
│   │   │                          reads the output; resolve_identities decides which
│   │   │                          requested test a result belongs to — kept apart
│   │   │                          because only the second can be *ambiguous*, and an
│   │   │                          ambiguity absorbed into a parser becomes a
│   │   │                          confident wrong answer.
│   │   ├── coverage_scan.py       Real line coverage for Test Manager Tab 2, and the
│   │   │                          cache that dates it.
│   │   ├── test_gap_report.py     Cross-references a branch diff with coverage gaps.
│   │   ├── test_gen_llm.py        AI-powered test content generation.
│   │   ├── test_lock.py           One test run per project at a time. A second run is
│   │   │                          refused rather than queued.
│   │   ├── doctor_rules.py        Anti-monolith audit rules — the Doctor's checks,
│   │   │                          with no Tk in sight.
│   │   ├── multi_remote.py        Pushing one branch to several remotes, safely.
│   │   ├── remote_providers.py    What differs between GitHub, GitLab and Codeberg.
│   │   ├── private_repo.py        Pure sync helper for private local git repos.
│   │   ├── pr_body_refresh.py     Regenerate the manager-owned region of an existing
│   │   │                          PR body, leaving the rest of it alone.
│   │   ├── merge_body.py          Turn the CHANGELOG's [Unreleased] block into a
│   │   │                          merge-commit body.
│   │   ├── gh_ci_status.py        GitHub Actions status for the branch you are
│   │   │                          actually on — a push run being green says nothing
│   │   │                          about the PR's blocking job.
│   │   ├── commit_request.py      Commit-request handoff — external tools propose
│   │   │                          commits, the manager handles them.
│   │   ├── worktree_cleanup.py    Removing a worktree, and surviving the half-state
│   │   │                          Windows leaves when a directory is still held.
│   │   ├── worktree_health.py     Detect + repair git worktrees with no tokensave
│   │   │                          index.
│   │   ├── baseline_blocks.py Compiles an InstructionPolicy into the fleet
│   │   │                          baseline and detects drift. Offers NO function
│   │   │                          returning a policy from Markdown - the artifact
│   │   │                          must never become a second source of truth.
│   │   ├── claude_hooks.py        One owned Claude Code hook, described by a
│   │   │                          HookSpec row rather than written twice. Shared
│   │   │                          by read_nudge and session_note: interpreter
│   │   │                          resolution, ownership BY SCRIPT (a matcher change
│   │   │                          migrates in place; tests/test_claude_hooks.py runs the
│   │   │                          invariants over every spec), backup +
│   │   │                          atomic settings write, install AND uninstall.
│   │   ├── claude_tasks.py        Pure functions for scanning Claude Code sessions and
│   │   │                          git worktrees.
│   │   ├── proc_kill.py           Terminate a process, with the semantics the caller
│   │   │                          needs — a tree kill orphans nothing, which is what
│   │   │                          leaves a lock nobody can see.
│   │   ├── vscode_tasks.py        The VS Code project files the Manager writes.
│   │   ├── vscode_mcp_logs.py     What VS Code's own logs say about MCP servers.
│   │   ├── vscode_extension.py    The extension's three versions -- source package.json,
│   │   │                          the manifest inside the built .vsix, and what the
│   │   │                          editor reports. They never met, so it went three
│   │   │                          minor versions stale with nothing able to say so.
│   │   ├── findings.py            The one shape every diagnostic producer emits.
│   │   ├── manager_ipc.py         An inbox the running Manager drains, and a way to
│   │   │                          raise it. Request ids are derived from a hash of the
│   │   │                          canonicalised request, in Python only, so two
│   │   │                          spellings of one directory cannot produce two
│   │   │                          authorization verdicts.
│   │   ├── cross_project_search.py Search several indexed projects at once.
│   │   ├── source_watch.py        Detect that the manager's own source changed since
│   │   │                          it started.
│   │   ├── window_capture.py      Capture a window to a PNG without it being on
│   │   │                          screen.
│   │   ├── io_utils.py            Shared IO helpers for the patcher modules.
│   │   └── ui.py                  UI helpers shared across controllers and dialogs.
│   │
│   ├── dialogs/                   62 dialog / panel modules — a tk.Toplevel per file,
│   │                          plus the panels the bigger dialogs are built from.
│   │   ├── release_wizard.py      ReleaseWizardDialog + _ReleaseCtx (paired)
│   │   ├── release_run_dialog.py  ReleaseRunDialog: Prepare, edit the summary, Make release, watch the steps; used
│   │   │                          for a project whose workflow drafts from a tag
│   │   ├── mcp_config.py          MCPConfigDialog
│   │   ├── ai_code_review.py      AICodeReviewDialog
│   │   ├── git_commit.py          GitCommitDialog
│   │   ├── ollama_model_mgr.py    OllamaModelManagerDialog
│   │   ├── gitignore.py           GitignoreDialog
│   │   ├── github_setup.py        GitHubSetupDialog
│   │   ├── retrofit.py            RetrofitDialog
│   │   ├── scaffold.py            ScaffoldDialog
│   │   ├── snippet_edit.py        SnippetEditDialog
│   │   ├── shadow_links.py        ShadowLinksDialog
│   │   ├── housekeeping.py        HousekeepingDialog — stale tokensave entries +
│   │   │                          redundant *.bak cleanup. Presentation only;
│   │   │                          never claims an outcome it hasn't re-scanned.
│   │   ├── set_remote.py          SetRemoteDialog
│   │   ├── merge_pr.py            MergePRDialog
│   │   ├── new_branch.py          NewBranchDialog
│   │   ├── switch_branch.py       SwitchBranchDialog (+ static pick() helper)
│   │   ├── assign_category.py     AssignCategoryDialog
│   │   ├── rename_project.py      RenameProjectDialog — preflight findings, typed
│   │   │                          confirmation on session evidence, re-preflight
│   │   │                          immediately before mutating (helpers/project_rename.py)
│   │   ├── untrack_ignored.py     UntrackIgnoredDialog
│   │   ├── tool_manager.py        v4.8 ToolManagerDialog — unified install/update/
│   │   │                          uninstall for both code-graph tools in one dialog.
│   │   │                          Per-tool rows show binary status + MCP wiring;
│   │   │                          shared output log pane; sticky-bottom Close bar.
│   │   │                          Cascading uninstall (MCP cleanup first, non-fatal
│   │   │                          per G-D; binary removal second, fatal). G-F:
│   │   │                          _persist_cfg_clear helper makes save()-after-mutate
│   │   │                          visible at every callsite. G-G: _set_row_busy
│   │   │                          synchronously before worker spawn; try/finally
│   │   │                          guarantees state restore.
│   │   ├── codegraph_mcp_picker.py v4.7 CodegraphMCPPickerDialog — per-agent MCP-wiring
│   │   │                          picker (claude / cursor / codex / opencode).
│   │   │                          Destination-path detection (instant, no subprocess
│   │   │                          at open). --no-permissions advanced toggle for
│   │   │                          Claude Code. Sticky-bottom Install/Cancel bar.
│   │   ├── scrub_history.py       v4.5 ScrubHistoryDialog — advanced "erase from all
│   │   │                          history" privacy feature with 9-layer safety net.
│   │   │                          Opens from GitignoreDialog → "⚙ Advanced". Detects
│   │   │                          filter-repo, offers one-click pip install if absent;
│   │   │                          auto-untrack-and-commit preamble; affected-commits
│   │   │                          display; auto backup branch; confirmation-phrase
│   │   │                          typing gate; force-push guidance post-scrub.
│   │   │                          v4.10: file-picker rewritten as Canvas+Scrollbar
│   │   │                          with collapsible ▼/▶ toggle (no 20-item cap, fully
│   │   │                          scrollable, bind_mousewheel); origin URL is
│   │   │                          snapshotted before scrub and auto-restored if
│   │   │                          filter-repo deletes it (three-fallback chain:
│   │   │                          same-session URL → preflight dict → askstring).
│   │   ├── instruction_composer.py InstructionComposerDialog - agent policy as
│   │   │                          toggles. Reads ownership FIRST and refuses a
│   │   │                          foreign install; shows policy delta above
│   │   │                          artifact delta, fleet exposure in fleet units,
│   │   │                          and never recompiles on open. Apply also
│   │   │                          upserts (or pastes) the Cursor User Rule once.
│   │   ├── instructions_overview.py InstructionsDialog - fleet instruction-chain view.
│   │   ├── batch_commit.py        BatchCommitDialog - ONE prompt for what a bulk action wrote.
│   │   │                          Shows what is provably ours per project, the exact
│   │   │                          files, and a rule-built message a person may edit.
│   │   ├── instructions_split.py  SplitProposalDialog - the oversized-chain offer.
│   │   │                          Per project, never bulk.
│   │   ├── relocate.py            RelocateDialog — one action for "this install
│   │   │                          moved", replacing a four-surface scavenger hunt.
│   │   │                          Writes nothing of its own; config BEFORE projects,
│   │   │                          because the include line derives from template_dir.
│   │   ├── extension_manager.py   ExtensionManagerDialog — the VS Code extension's
│   │   │                          lifecycle made visible, beside the Tool Manager
│   │   │                          button it is modelled on. Shows all three versions.
│   │   ├── test_manager.py        v4.13 TestManagerDialog — opens from Help tab
│   │   │                          "🧪 Test Manager…" button (replaces v4.12's "Run
│   │   │                          Smoke Tests" button). 4-tab notebook covering the
│   │   │                          full test lifecycle:
│   │   │                            Tab 1 — Run + View (per-file last-run state,
│   │   │                              ▶ Run All / Run Selected / 🛑 Stop, 🔁 Sync PR
│   │   │                              Checklist via helpers/pr_checklist.py).
│   │   │                            Tab 2 — Coverage Gaps (filename heuristic; click
│   │   │                              "Add Tests for Selected" → jumps to Tab 4).
│   │   │                            Tab 3 — Stale Tests (AST top-level imports only;
│   │   │                              per-row Mark-as-still-valid + Delete).
│   │   │                            Tab 4 — Scaffold generator (4 template kinds:
│   │   │                              pure_helper / subprocess_helper / dialog_tk /
│   │   │                              blank; live preview + Generate).
│   │   │                          Visual template: roadmap_mgr.py (Notebook + Treeview).
│   │   │                          See memory/test_manager.md for the decision tree.
│   │   ├── cost_viewer.py         SavingsDialog (savings/spend/opportunity; bg-threaded)
│   │   ├── refactor_scout.py      RefactorScoutDialog — scrollable findings panel grouped
│   │   │                          by kind. Per-card checkboxes + selection toolbar (All/None/
│   │   │                          per-kind). Three batch footer actions: clipboard briefing,
│   │   │                          Claude CLI temp-file handoff, Ask-tab seed. Per-card:
│   │   │                          Investigate (seeds Ask tab) + Ignore (persists md5 ID).
│   │   │                          _clean_symbol strips tokensave's doubled file-path prefix.
│   │   │                          MouseWheel binding unregistered on close. Roadmap-3 P6.
│   │   ├── checks_dialog.py       ChecksDialog — four toggleable pre-merge checks
│   │   │                          (syntax/pyflakes/doctor/claude). Concurrent
│   │   │                          ThreadPoolExecutor; large-diff askyesno on main
│   │   │                          thread; Doctor called via _audit_project_tree
│   │   │                          directly (pure fn, no subprocess). cfg.raw
│   │   │                          ["checks_enabled"] persists toggle state.
│   │   │                          cancel_futures=True on close. Roadmap-3.
│   │   ├── proposal.py            WriteProposal dataclass + ProposalDialog +
│   │   │                          ProposalBridge (P1 — race-safe _resolve under Lock,
│   │   │                          5-min event.wait timeout, WM_DELETE_WINDOW = reject,
│   │   │                          post-timeout expired-state UX, automated test harness
│   │   │                          in __main__ covering 4 race-safety paths)
│   │   ├── doc_drafter.py         DocDrafterDialog — 📝 Doc Updates… 7-tab registry-
│   │                              driven dialog (CHANGELOG / README / ARCHITECTURE /
│   │                              ROADMAP / MEMORY / TOKENSAVE_GUIDE / Generic).
│   │                              Per-tab thread isolation via _tab_state[key]["stop"]
│   │                              identity (generation token). v4 hardening:
│   │                              PromptBuildResult, read-only warning banner above
│   │                              text widget, _suppressed_modified context manager,
│   │                              Python-side mismatch askyesno short-circuit,
│   │                              _draft_tick elapsed-time status bar, HARD_TIMEOUT
│   │                              self-enforced at 310 s (G6). ALL applies route
│   │                              through ProposalBridge.
│   │   ├── mcp_blocks_panel.py    One block per MCP config file: header, badge,
│   │   │                          diff, actions.
│   │   ├── mcp_duplicates_panel.py The duplicate ~/.claude.json project-key panel.
│   │   ├── mcp_overview_panel.py  The MCP dialog's front door: headline (can anything
│   │   │                          serve the wrong project?), per-project table (how is
│   │   │                          THIS one served?), and the Show-details toggle that
│   │   │                          reveals the five original panels. Badges come from
│   │   │                          `service`, never from `tier`.
│   │   ├── mcp_migration_panel.py Drives the user-scope tokensave retirement,
│   │   │                          including the background verification pass.
│   │   │                          States that the migration would make *worse*
│   │   │                          are counted separately from bound ones.
│   │   ├── mcp_desktop_panel.py   The Claude Desktop retirement UI.
│   │   ├── mcp_cursor_panel.py    CursorBindingMixin — the Cursor section of the
│   │   │                          MCP dialog. A separate panel because Cursor has no
│   │   │                          trust gate and does not rewrite its own config; a
│   │   │                          malformed file gets no Bind button, only Open.
│   │   ├── tokensave_mcp_picker.py TokensaveMCPPickerDialog — wire tokensave into AI
│   │   │                          agents from the Manager.
│   │   ├── tokensave_daemon_manager.py TokensaveDaemonManagerDialog — list + stop running
│   │   │                          tokensave MCP servers.
│   │   ├── codegraph_daemon_manager.py CodegraphDaemonManagerDialog — the CodeGraph
│   │   │                          equivalent.
│   │   ├── cross_project_search.py CrossProjectSearchDialog — one query across
│   │   │                          several indexed projects.
│   │   ├── doc_drafter_support.py DocDrafterDialog support objects — backend
│   │   │                          resolution, draft tick, tab factory.
│   │   ├── private_repo_setup.py  PrivateRepoSetupDialog — wizard for creating a
│   │   │                          local-only git repo.
│   │   ├── private_repo_mgr.py    PrivateRepoManagerDialog — manage an existing one.
│   │   ├── remote_setup.py        RemoteSetupDialog — the first-push wizard, for any
│   │   │                          forge.
│   │   ├── remotes_manager.py     RemotesManagerDialog — choose which remotes a push
│   │   │                          goes to.
│   │   ├── workspace_builder.py   WorkspaceBuilderDialog — assemble a VS Code
│   │   │                          .code-workspace descriptor.
│   │   ├── settings_ai.py         AISection — the AI blocks of the Settings dialog.
│   │   ├── agent_task_dialog.py   AgentTaskDialog — hand a task to an agent; shows WHERE it will work,
│   │   │                          WHAT it may do, and why a launch is refused (check_launch off-thread)
│   │   ├── settings_integration.py  The preset picker + "Check Claude/Cursor setup" panel on the AI page;
│   │   │                          presets write the FORM, not the config; the check runs off the Tk thread.
│   │   │                          Also the "Repair Cursor hooks…" and "Refresh snapshots…" buttons (each asks first)
│   │   ├── settings_codegraph.py  CodegraphSection — the CodeGraph block.
│   │   ├── settings_pyscope.py    PyScopeSection — the PyScope block. Three status
│   │   │                          rows and no install action; UiPumpMixin, because
│   │   │                          the probe is a subprocess
│   │   ├── settings_paths.py      PathsSection — the Paths and Git-tools blocks.
│   │   ├── settings_projects.py   ProjectsSection — the search-root list. Owns a
│   │   │                          snapshot() because a Treeview is not a tk var.
│   │   ├── settings_git.py        GitPolicySection — auto-commit, .mcp.json ignore,
│   │   │                          pre-commit hook (apply_hook, a side effect run
│   │   │                          AFTER the save commits), Agent Policy launcher.
│   │   ├── settings_mcp.py        McpStatusSection — read-only MCP summary + the
│   │   │                          configurator launcher. Two pure helpers.
│   │   └── settings_section.py    The section contract (save_into / bind_dirty /
│   │                              optional snapshot) and bind_vars. No widgets.
│   │
│   └── controllers/               Tab controllers + Round-5 sub-controllers extracted
│       │                          from the original god classes. Each takes cfg via
│       │                          callback injection (never a parent reference).
│       ├── projects_tab.py        ProjectsTabController (thin orchestrator after Round 5
│       │                          extracted 9 sub-controllers — ~51 direct methods).
│       │                          Right-click context menu includes 📝 Doc Updates… →
│       │                          opens DocDrafterDialog (Roadmap-6 Tier B).
│       ├── git_tab.py             GitTabController (push/pull/release/Draft PR/Open PR
│       │                          on GitHub — ~38 direct methods after Roadmap-2 P4
│       │                          extracted BranchManagementController).
│       │                          _extract_pr_title — parses first bullet under
│       │                          ## Summary of Changes for the title field pre-fill.
│       │                          _create_pr_via_gh — background-threaded gh pr create
│       │                          (--title/--body-file/--base; strips origin/ prefix;
│       │                          deletes temp file on success; shows URL + open prompt).
│       │                          _open_pr_via_gh — gh pr create --web (browser pre-fill).
│   │   ├── push_pull_ctrl.py      PushPullController - every command that talks to
│   │   │                          a REMOTE over git's own transport. Takes the
│   │   │                          parent's _post rather than a second UI pump.
│   │   ├── requests_ctrl.py       RequestsController - the file-based IPC inbox.
│   │   │                          _REQUEST_HANDLERS is an allowlist: an unknown
│   │   │                          action is REJECTED, not ignored.
│   │   ├── startup_checks_ctrl.py StartupChecksController - the four post-launch
│   │   │                          checks AND the stagger that keeps their dialogs
│   │   │                          and log writes off each other. The fourth,
│   │   │                          `check_cursor_hooks`, is log-only and also runs
│   │   │                          after a tokensave upgrade.
│       ├── branch_mgmt_ctrl.py    BranchManagementController (P4 — new/switch/merge/
│       │                          delete-branch cluster extracted from GitTabController;
│       │                          merge orchestration decomposed into _prepare_merge_sources
│       │                          + _confirm_merge + _merge_worker + _explain_merge_failure)
│       ├── ask_tab.py             AskTabController (🤖 Ask tab — Stage 2 chat).
│       │                          seed_question(text, path) — public method added R3 P6;
│       │                          switches notebook tab, populates entry, auto-sends after
│       │                          50ms tick defer. Refuses while agent run is in flight.
│       ├── snippets.py            SnippetsController (📚 Reference tab)
│       ├── settings_tab.py        SettingsTabController — the ⚙ Settings tab: five
│       │                          pages, one staged save transaction, and the dirty
│       │                          bar. Composition only; sections keep their own
│       │                          semantics. Replaces dialogs/settings.py.
│       ├── help_tab.py            HelpTabController (❓ Help tab; extracted from App)
│       ├── update_poller.py       UpdatePollerController (tokensave version probe +
│       │                          GitHub release polling; extracted from App).
│       │                          Also exposes cmd_integration_check() — runs
│       │                          scripts/check_tokensave_integration.py in a
│       │                          background thread and shows output in a
│       │                          scrolledtext Toplevel dialog)
│       ├── codegraph_ctrl.py      CodeGraphController (init/sync/status/remove)
│       ├── output_pane.py         OutputPaneController — the OUTPUT pane below the
│       │                          notebook in a vertical tk.PanedWindow. Read-only
│       │                          via a Tcl command proxy (never state=DISABLED,
│       │                          never a Python proxy); pop-out is a Tk text PEER
│       │                          in a Toplevel; `output_pane_height` is a
│       │                          preference saved on sash release, clamped only
│       │                          on restore. UI-thread only: App._log is the
│       │                          cross-thread boundary.
│       ├── pyscope_ctrl.py        PyScopeController (analyze/open/register/status).
│       │                          cmd_register is the Manager's only mutation of
│       │                          PyScope state and never runs automatically
│       ├── handoff_project_ctrl.py The Projects tab's "agent handoff here" entry (label + confirm +
│       │                          write), kept out of projects_tab.py near its size cap
│       ├── doctor_ctrl.py         DoctorController — the SINGLE authority on running
│       │                          `tokensave doctor` (one env helper, one subprocess
│       │                          shape). scan_stale / purge_stale / verify_purge /
│       │                          open_purge_terminal, plus the P0 monolith audit
│       │                          (file/method/class/complexity caps via AST walk +
│       │                          non-Python line-count check; exposes
│       │                          count_methods_in_class for verification scripts).
│       │                          NB doctor writes its report to STDERR and colours
│       │                          regardless of NO_COLOR — callers must merge and
│       │                          strip ANSI themselves.
│       ├── housekeeping_ctrl.py   HousekeepingController — async orchestration for the
│       │                          Housekeeping dialog. Delegates every doctor run to
│       │                          DoctorController; asks helpers/housekeeping.py for
│       │                          findings. Never shells out itself.
│       ├── scaffold_ctrl.py       ScaffoldRetrofitController
│       │                          Retrofit runs two INDEPENDENT steps: the CLAUDE.md
│       │                          @include, and the index. Gating the second on the
│       │                          first is what made every scaffolded project unable
│       │                          to obtain an index through this button. Imports
│       │                          graph_trust.index_state (may we initialise?) and
│       │                          sync_service.run_init (do it) — never `tokensave
│       │                          init` inline.
│       ├── sync_ctrl.py           SyncStatusController (sync, sync_all, force_sync)
│       ├── fileops_ctrl.py        FileOpsController (open folder/editor, copy path)
│       ├── shadowlinks_ctrl.py    ShadowLinksController
│       ├── git_ops_ctrl.py        GitOpsController (git log/commit/AI-review/init/
│       │                          manage-gitignore/untrack-ignored from Projects tab)
│       ├── ai_tasks_ctrl.py       AITasksController — long-running AI write tasks.
│                                  Shipped: Stage 3 CHANGELOG drafter (cmd_draft_changelog),
│                                  Stage 4 Refactor scout (cmd_refactor_scout),
│                                  Roadmap-3 check runner (cmd_run_checks /
│                                  TASK_RUN_CHECKS — opens ChecksDialog on main
│                                  thread; no background thread needed here, the
│                                  dialog owns its own ThreadPoolExecutor).
│                                  Per-task per-project lock (_running set).
│                                  Orchestrates only; all shared infra in helpers/.
│                                  CLI briefing via temp .md file-handoff pattern
│                                  (avoids cmd.exe /k newline-as-Enter quirk).
│       ├── tasks_tab.py           TasksController — owns the Tasks tab (view dropdown:
│       │                          active sessions, history & worktrees, agent tasks, MCP servers).
│       ├── orchestration_ctrl.py  AgentTasksPanel — the "Agent tasks" view: list, start, cancel,
│       │                          accept / reject (merges nothing), discard copy (branch kept)
│       ├── command_bar_ctrl.py    CommandBarCtrl sub-controller.
│       ├── missing_rows.py        Projects-tab "Not found" group: rows + right-click menu
│       ├── project_sync_ctrl.py   ProjectSyncCtrl sub-controller.
│       ├── pr_draft_ctrl.py       PRDraftCtrl sub-controller — PR body generation and
│       │                          the base-branch override.
│       ├── test_gap_ctrl.py       TestGapCtrl sub-controller — branch diff to changed
│       │                          files without tests to generated stubs.
│       ├── commit_request_banner.py CommitRequestBanner — the Git tab's commit-request
│       │                          handoff banner.
│
├── scripts/                       Source-only developer tools (NOT shipped in dist\)
│   ├── changelog.py               Launcher for helpers/changelog_fragments.py
│   ├── readme_fragments.py        Launcher for helpers/readme_fragments.py
│   ├── adopt_release.py           Launcher for helpers/release_starters.py (list / tokens / adopt)
│   ├── release_info.py            Rendered from the release-info starter for this repo: tag must equal
│   │                              constants.APP_VERSION; notes are that version's CHANGELOG section
│   ├── frozen_smoke.py            Launcher: version resource + CLI + GUI layers for a folder of built exes
│   ├── build_help_bundle.py       Generates src/_help_bundle.py (gitignored) for the GUI compile; build.ps1 removes it
│   ├── make_release_zip.py        Launcher: dist\ -> release/Tokensave-Manager-v<ver>-windows.zip + sums
│   ├── make_installer.py          Launcher: drive a test installer, then build release/...-setup.exe from the zip
│   ├── drive_installer.py         Launcher: the driven install/upgrade/uninstall scenarios on their own
│   ├── check_tokensave_integration.py
│                                  Free deterministic audit script (~130 lines, pure
│                                  stdlib). Checks: (1) installed tokensave version via
│                                  --version, (2) upstream-issues/ STATUS fields,
│                                  (3) stale snippet references (tools listed in
│                                  CHANGELOG ### Removed that still appear in
│                                  src/prompts.py snippet bodies). Exit code always 0.
│                                  Run AFTER tokensave upgrade + git pull so local files
│                                  match the new version. Launched by the manager's
│                                  "🔍 Check integration" button (Settings) or right-click
│                                  menu; also runnable standalone from a terminal.
│   ├── gen_commands_ts.py         Generates the VS Code extension's command table.
│   ├── split_doc_drafter.py       One-shot refactor helpers, kept for reference.
│   ├── split_help_tab.py          Ditto — the help-tab split.
│   └── drive/                     Committed inputs for the in-process drive harness
│                                  (src/debug_drive.py). geometry-sweep.json walks every
│                                  tab reporting laid-out geometry; geometry-selftest.json
│                                  reports the same window twice, the second pass with an
│                                  impossible tolerance — run it whenever a clean sweep
│                                  looks too good, because '0 findings' and 'the scan is
│                                  broken' are otherwise identical output. See its README.
│
├── templates/                     Data files used by the manager + shipped in dist\
│   ├── claude-md-template.md      reference text for spotting an untouched BASIC_INSTRUCTIONS.md
│   ├── project-baseline.md        Universal rules file — @included by retrofitted projects
│   ├── nuitka-build.ps1.template  Generic Nuitka build script template (PowerShell)
│   ├── nuitka-build.py.template   Python-based alternative build script
│   ├── nuitka-build.bat.template  One-line bat launcher template for other projects
│   ├── NUITKA_GOTCHAS.md          Nuitka pitfalls reference (14 known issues with fixes)
│   ├── drive/                     Live-driver starting point: drive_ledger.py (== the
│   │                              Manager's), drive_core.py, debug_drive_tk.py, debug_drive_qt.py, window_capture.py, run_isolated.py, README. Scaffolded
│   │                              into NEW projects only; never refreshed.
│   └── gotchas/                   Cross-project failure modes, indexed by project-baseline.md
│       ├── windows-filesystem.md      Directory locks, 8.3 paths, venv moves
│       ├── customtkinter.md           Appearance mode, Tk roots, after() teardown
│       ├── shared-python-packages.md  Module aliasing, PEP 420, editable installs
│       └── agent-scripting.md         Escape mangling, atomic edits, bulk renames
│
├── dist/                          Build output — zip and ship this folder
│   ├── tokensave-manager.exe
│   ├── tokensave-wrapper.exe
│   ├── manager-config.json        Clean config (user fills in on first run)
│   ├── manager-config.example.json
│   ├── TOKENSAVE_GUIDE.md
│   ├── CHANGELOG.md
│   ├── templates\                 All template files (copied by build.ps1)
│   └── docs\                      GITHUB_GUIDE.md, ARCHITECTURE.md, ARCHITECTURE_TOKENSAVE.md
│
├── vscode-extension/              The VS Code extension. TypeScript in `src/`,
│   │                              compiled to `out/`; `.vscodeignore` keeps both
│   │                              `src/` and `test/` out of the shipped .vsix.
│   ├── src/extension.ts           activate(), command registration, the refresh
│   │                              triggers, and the narrow TestApi activate()
│   │                              returns for the live suite. Propose-only: it may
│   │                              file a commit request and nothing else.
│   ├── src/tree.ts                Projects view. Every action node carries the
│   │                              folder it belongs to, so a command cannot be
│   │                              aimed at a sibling in a multi-root workspace.
│   ├── src/savings.ts             Savings & Spend webview. The page script lives
│   │                              inside a TS template literal — a backtick
│   │                              anywhere in it, comments included, closes the
│   │                              string. Data arrives by postMessage and is never
│   │                              concatenated into the document.
│   ├── src/status.ts              Status bar, PINNED to a folder rather than
│   │                              following the active editor: an item whose
│   │                              subject moves as you navigate is never *known*
│   │                              to be wrong. Plus Debouncer and Sequence.
│   ├── src/cli.ts                 Runner resolution + the envelope/exit-code
│   │                              contract, restated from `src/cli.py`.
│   ├── src/commands.ts            GENERATED from helpers/commands.py by
│   │                              scripts/gen_commands_ts.py. A test fails when
│   │                              it goes stale.
│   ├── src/testing.ts             Test Explorer. Discovers nothing and attributes
│   │                              nothing itself — `tests --detail` and
│   │                              `test-run` do both in Python. No Debug
│   │                              profile: that is ms-python's job. Item ids are
│   │                              percent-encoded because VS Code rejects a NUL.
│   ├── src/discovery.ts           ONE test-discovery cache with ONE invalidation
│   │                              source, shared by the Explorer and the lens.
│   │                              Two caches would refresh on two schedules.
│   ├── src/manager.ts             Opens the RUNNING Manager's dialogs through the
│   │                              request inbox. Files through the CLI so Python
│   │                              keeps sole authority over request identity.
│   │                              Renders all five ledger states distinctly.
│   ├── src/tasks.ts               TaskProvider over the table's `task` flag.
│   │                              ProcessExecution, never Shell — a shell task
│   │                              re-splits `D:\Claude Co worker\...` on the space.
│   ├── src/lens.ts                CodeLens. Says "no filename-matched test", never
│   │                              "no tests": the scan underneath is a filename
│   │                              heuristic and cannot prove the stronger claim.
│   ├── src/onsave.ts              Checks on save, off by default. Per-file
│   │                              generation counters so a slow run cannot
│   │                              resurrect findings a newer one superseded.
│   ├── src/setup.ts               Three states, not two: unconfigured, CONFIGURED
│   │                              BUT BROKEN, working. Verification runs the CLI
│   │                              rather than checking a string is non-empty.
│   ├── test/*.test.js             Stub suite — the decisions, headless, in under a
│   │                              second against `test/vscode-stub.js`.
│   ├── test/integration/          LIVE suite: boots a real editor and holds the
│   │   │                          real `vscode` module. Covers what the stub
│   │   │                          cannot — command registration, rendered tree
│   │   │                          rows, the Problems panel, the webview document.
│   │   ├── runTests.js            Launcher; builds the disposable multi-root
│   │   │                          fixture and REFUSES to start if it stops
│   │   │                          producing the states the tests assert about.
│   │   ├── runTestsVsix.js        Same, against the packaged .vsix. Note
│   │   │                          `--disable-extensions` inverts here — see the
│   │   │                          module header.
│   │   ├── shared.js              Everything before the launch, so the two
│   │   │                          launchers cannot drift.
│   │   ├── mutations.js           Breaks each protected property and requires the
│   │   │                          test written for it to object. 13/13 caught.
│   │   ├── keep-out-of-the-way.ps1 Minimises test-host windows so a run does not
│   │   │                          repeatedly steal the foreground.
│   │   └── suite/harness.js       ~100 lines replacing Mocha; refuses a run of
│   │                              zero tests.
│   └── DEVELOPMENT.md             Which suite a new test belongs in, the focus
│                                  problem, and the gotchas worth knowing first.
│
├── tests/                         v4.12 pytest test suite — wired into CI as a
│   │                              first-class gate (`.github/workflows/ci.yml`).
│   │                              One file per module or dialog; no catch-all
│   │                              suite (Roadmap-9 Phase 3 split the last one).
│   ├── conftest.py                Shared fixtures: `tk_root` (session-scoped Tk
│   │                              root, sidesteps Windows init.tcl flakiness),
│   │                              `wait_for` (G-G/G-M event-loop-driving poll),
│   │                              `patch_after` (G-A/G-H AfterHarness for
│   │                              recursive after() loops), `fake_home` (G-F
│   │                              per-test HOME/APPDATA redirect), `mock_config`.
│   ├── test_doc_drafter_quality.py 74 tests — truncation, prose-vs-markup,
│   │                              wrapped bullets, alignment scoring.
│   ├── test_doc_grounding.py      10 tests — dedup-first order + per-source cap.
│   ├── test_install_tokensave.py  26 tests — download/unpack + Zip-Slip guard.
│   ├── test_mcp.py                8 tests — agent MCP wiring detection.
│   ├── test_ci_yaml_semantics.py  14 tests — which CI job gates vs warns.
│   ├── test_runner_io.py          12 tests — hook GUI fallback when stderr
│   │                              is swallowed (never fails the hook).
│   ├── test_geometry_predicates.py 25 tests — pure predicates on CONSTRUCTED rectangles.
│   │                              Each reports its defect AND stays silent when clean.
│   ├── test_geometry_scan.py      9 tests (@mark.tk) — extraction against a real window.
│   │                              Asserts the POPULATION measured, and forces a finding
│   │                              from clean geometry so a clean run means something.
│   ├── test_no_import_time_path_resolution.py
│   │                              G-L pre-flight: imports every src/ module with
│   │                              sentinel env vars; fails if any module captured
│   │                              a user-path at import time (would silently
│   │                              break fake_home for dialog tests).
│   ├── test_ci_workflow.py        22 tests — generate_github_workflow YAML.
│   ├── test_prepush_hook.py       26 tests — hook install/remove + G-K msgbox.
│   ├── test_quality_checks.py     12 tests — subprocess-mocked syntax/pyflakes.
│   ├── test_git_scrub.py          27 tests — filter-repo argv (safety-critical).
│   ├── test_codegraph_freshness.py 19 tests — health tiers + autosync debounce.
│   ├── test_install_codegraph.py  19 tests — npm argv (G-A + G-B).
│   ├── test_dialog_checks.py      13 tests (@mark.tk) — ChecksDialog buttons.
│   ├── test_dialog_tool_manager.py 13 tests (@mark.tk) — cascade uninstall ORDER.
│   ├── test_dialog_codegraph_mcp_picker.py
│   │                              8 tests (@mark.tk) — agent detection + argv.
│   └── test_dialog_scrub_history.py
│                                  7 tests (@mark.tk) — filter-repo gate + scrub argv.
│
│  Run all:    pip install -r requirements-dev.txt && python -m pytest
│  Pure-only:  python -m pytest -m "not tk"
│  Tk-only:    python -m pytest -m tk           (Linux: xvfb-run -a python -m pytest -m tk)
│  In-app:     Help tab → "🧪 Test Manager…" (subprocess-launched, streamed UI)
│
├── logs/
│   └── manager.log                Rotating log (500 KB x 5 backups)
│
└── docs/
    ├── ARCHITECTURE.md             This file
    ├── ARCHITECTURE_TOKENSAVE.md   tokensave tool internals reference
    ├── AGENT_ARCHITECTURE.md       LocalAgent loop + tool registry + propose-only rules
    ├── AGENT_TOOL_CONTRACT.md      How a project becomes callable by an agent session: CLI as the
    │                               canonical seam, target- vs self-scoped tools, side-effect classes
    ├── AGENT_BACKENDS.md           How dispatch_llm / _call_llm resolve a configured
    │                               provider to a transport, and what each tier supports
    ├── UPGRADE_INTEGRATION.md      Tokensave upgrade workflow — 4-step sequence (upgrade →
    │                               git pull → 🔍 Check integration → 🔄 audit snippet)
    ├── ROADMAP.md                  Staged plan for local AI features (Stages 0–8)
    ├── VERIFICATION.md             Which technique owns which failure, and what this
    │                               project's guards are actually worth — the mutation
    │                               results, the population arithmetic, and the rules
    │                               for adding a guard that can fail. Covers the Tk
    │                               geometry oracle and the VS Code live suite, and
    │                               states what neither reaches: appearance
    ├── MCP_INTEGRATION_GOTCHAS.md  Field manual: UWP path redirection, wrapper stdio bug,
    │                               Connectors UI vs legacy config, live-reload paths
    ├── WINDOWS_WORKTREE_CLEANUP.md Field manual: why deleting a Claude Code worktree
    │                               half-works, the two lock holders, and how to find
    │                               which tokensave serve pins an index
    ├── WINDOWS_CONPTY_FINDINGS.md  Why the pseudoconsole transport was built and
    │                               abandoned, with the full diagnostic
    ├── vscode-mcp-matrix.md        Which client, through which host, reads which
    │                               config — and so which tokensave serves which project
    ├── GITHUB_GUIDE.md             Beginner GitHub guide (concepts, setup, daily workflow)
    ├── tracked-issues.json         Upstream issue numbers the integration check follows
    └── upstream-issues/            Drafts of bugs filed against upstream tools
        ├── tokensave-hook-quoting.md       [FIXED v6.0.0 #81] path-quoting bug in install --agent claude
        ├── tokensave-health-details.md     [FIXED v6.0.0 #82] tokensave_health details=true sub-scores
        ├── tokensave-daemon-stop-windows.md    [MOOT v6.0.0] --stop broken on Windows (daemon removed)
        ├── tokensave-daemon-child-no-window.md [MOOT v6.0.0] Daemon worker cmd-window flash (daemon removed)
        ├── tokensave-daemon-status-autostart.md [MOOT v6.0.0] Daemon autostart state in --status (daemon removed)
        ├── tokensave-discover-token-estimates.md   [FILED #474] discover token estimates
        └── archived/                       Issues confirmed closed upstream.
            │                               Each carries a RESOLVED: block beneath
            │                               its STATUS line, because the archiver
            │                               rewrites STATUS to a generic "CLOSED,
            │                               verified via GitHub API" — true, and
            │                               silent about which release fixed it.
            ├── tokensave-redundancy-tool.md         [SHIPPED v6.0.0 #83]
            ├── tokensave-glob-matcher-coverage.md   [closed]
            ├── tokensave-served-root-not-reported.md [CLOSED #437]
            ├── tokensave-worktree-index-resolution.md [closed]
            ├── tokensave-settings-write-on-readonly-query.md [FIXED v7.11.0 #419]
            │                               NOT in the 7.11 release notes, so a
            │                               changelog-driven audit reports it open
            │                               forever — verified directly instead
            ├── tokensave-serve-db-lock-unidentifiable.md [FIXED v7.11.0 #421]
            ├── tokensave-cost-export-token-fields.md   [FIXED v7.11.0 #472]
            └── tokensave-cost-tokens-saved-unscoped.md [FIXED v7.11.0 #473]
```

---

## Tokensave integration state: four separate truths

The binary version, the server version per project (`tokensave servers
--json`), the graph's provenance (`helpers/index_provenance.py`) and the
Claude rules artifact (`helpers/tokensave_rules.py`) fail independently and
are reported separately — never merged into one "tokensave is current" badge.
Measured 2026-09-12, straight after 7.11.1 → 7.12.1: binary and servers were
7.12.1, every graph had been built by an older extractor while its config said
7.12.1, and the rules file was still the 7.11.1 text. "Server current; graph
unknown" is a legitimate state and the report must be able to say it.

## Application architecture (post-Round 4)

### Module-load graph

```
app.py
  ├── state.py           — ManagerConfig (loaded once in App.__init__)
  ├── constants.py       — palette, regex, paths
  ├── theme.py           — _Tooltip
  ├── helpers/*          — pure / IO helpers (no UI)
  ├── dialogs/*          — 62 tk.Toplevel / panel modules
  └── controllers/*      — 31 tab and sub-controllers
        └── controllers/* each import the dialogs they instantiate
            (lazy in-handler imports for any cross-dialog cycle risk —
             see Rule 6 in CHANGELOG Round 4 Phase C decisions).
```

`state.py` sits at the bottom of the import graph. It uses lazy imports inside
`refresh_derived()` for `helpers.detection._detect_git` etc. so importing
`ManagerConfig` from a controller or dialog under `TYPE_CHECKING` is safe and
free of circular-import risk.

### The ManagerConfig contract

`App.__init__` constructs `self._cfg = ManagerConfig.load()` exactly once. Every
controller and dialog that needs settings access takes `cfg: ManagerConfig` via
`__init__` and stores it as `self._cfg`. Reads happen at execution time
(`self._cfg.git_exe`, `self._cfg.raw.get("editor_cmd")`) — **never** snapshot in
`__init__` (this is "Rule 3" in the CHANGELOG's Round 4 plan).

The seven derived fields are read-only `@property` getters that raise
`AttributeError` on direct assignment. The single supported mutation path is:

```python
self._cfg.raw.update(new_values_from_settings_dialog)
self._cfg.save()              # persist to manager-config.json
self._cfg.refresh_derived()   # recompute cached git_exe / codegraph_exe
```

That sequence is performed by `App._on_settings_saved`. Every other holder of
`self._cfg` automatically sees the new values because they're reading through
the same instance.

### Entry point

```python
# src/app.py — bottom of file
def main() -> None:
    if not _acquire_instance_lock():
        _bring_existing_to_front()
        sys.exit(0)
    app = App()
    app.mainloop()

if __name__ == "__main__":
    main()
```

`Launch TokenSave Manager.bat` invokes `python src/app.py`. `build.ps1` passes
`src/app.py` as the Nuitka entry point; the compiled binary is still named
`tokensave-manager.exe` for backward-compat with the bundled-wrapper detection
in `helpers/mcp.py`.

### Build targets — three, and the third is not optional

**`build.ps1` is gitignored** (it is generated from
`templates/nuitka-build.ps1.template`), so this is the tracked record of what it
must contain. A fresh checkout that regenerates it will lose the third target
unless it is re-added.

| Target | Entry | Console mode |
|---|---|---|
| `tokensave-manager.exe` | `src/app.py` | `disable` (GUI) |
| `tokensave-wrapper.exe` | `src/tokensave-wrapper.py` | `disable` (spawned by MCP clients) |
| **`tokensave-manager-cli.exe`** | **`src/cli.py`** | **`force`** |

The console mode is the whole point of the third target, not a detail. A binary
built with `--windows-console-mode=disable` has **no stdout at all**, so
exposing `src/cli.py` through either existing target would produce an exe whose
entire contract — one JSON envelope on stdout — is silently unreachable.

```powershell
$consoleCliArgs = @(
    "-m", "nuitka", "--onefile",
    "--windows-console-mode=force",
    "--include-package=helpers",   # cli.py imports lazily inside its handlers
    "--nofollow-import-to=tkinter", # must run where the GUI's deps are absent
    # ... the same numpy/scipy/pandas/matplotlib/sklearn/IPython/notebook
    #     exclusions the other two targets use ...
    "--remove-output", "--assume-yes-for-downloads",
    "--output-dir=$DIST",
    "--output-filename=tokensave-manager-cli.exe"
)
Build-Exe "$ROOT\src\cli.py" "tokensave-manager-cli.exe" $consoleCliArgs
```

Two limitations of the packaged CLI, both deliberate:

* **`checks` is unavailable.** It shells out to `sys.executable -m compileall` /
  `-m pyflakes`, and under onefile `sys.executable` is the extracted binary, not
  an interpreter. `cli._is_frozen()` reports this as exit 3 with an explanation
  rather than letting it surface as `[WinError 2]`.
* **Config is read from beside the exe** (`_CONFIG_PATH` = `<exe dir>/
  manager-config.json`), so a CLI shipped elsewhere finds none and commands
  needing `tokensave_exe` exit 3. Commands that need no config work anywhere.

### Legacy section (pre-Round 4 monolith)

The sections that follow were written when the GUI lived in a single
`src/tokensave-manager.py` file with module-level globals (`TOKENSAVE`,
`GIT_EXE`, `CODEGRAPH_EXE`, `BASIC_INSTRUCTIONS_TEMPLATE`,
`BASELINE_INCLUDE_LINE`, `_cfg`). Those globals are **gone**. The semantics
described below are still correct — substitute the global names mentally as
you read:

| Legacy reference (in this doc) | Post-Round-4 equivalent |
|---|---|
| `GIT_EXE` | `self._cfg.git_exe` |
| `TOKENSAVE` | `self._cfg.tokensave_exe` |
| `TEMPLATE_DIR` | `self._cfg.template_dir` |
| `CODEGRAPH_EXE` | `self._cfg.codegraph_exe` |
| `SEARCH_ROOTS` | `self._cfg.search_roots` |
| `BASIC_INSTRUCTIONS_TEMPLATE` | `self._cfg.basic_instructions_template` |
| `BASELINE_INCLUDE_LINE` | `self._cfg.baseline_include_line` |
| `_cfg[k]` / `_cfg.get(k)` | `self._cfg.raw[k]` / `self._cfg.raw.get(k)` |
| `_save_config(_cfg)` | `self._cfg.save()` |
| `global GIT_EXE; GIT_EXE = …` in `_on_settings_saved` | `self._cfg.refresh_derived()` (single call) |
| Module-level helpers (e.g. `_is_git_repo`) | Same name, now in `helpers/<module>.py` (e.g. `helpers/git.py`) |
| Dialog / controller classes | Same names, now one per file under `dialogs/` or `controllers/` |

Round 4 was a structural-only refactor — no behaviour changes. Every rule
about thread boundaries, `self.after(0, ...)`, `_git_begin_op` /
`_git_end_op`, `_offer_commit_after_change`, etc. is unchanged; only the
file location changed.

---

## `src/app.py` — Main Application (legacy text)

**No longer a single file, and this section is kept only for the class hierarchy below.** `src/app.py` is **1,320 lines**; the application is **183 files / ~74,200 lines** across `helpers/`, `controllers/` and `dialogs/`. The line this replaced claimed ~12,500 lines in one file, which was true before the Round-5 controller extraction and has been wrong by an order of magnitude since. Entry point is unchanged: `if __name__ == "__main__": App().mainloop()`.

### Class hierarchy

```
App (tk.Tk)
├── _style()              — ttk.Style configuration (Catppuccin Mocha theme)
├── _build()              — top-level layout: header + ttk.Notebook + log panel + credit bar
├── _build_projects_tab()
├── _build_reference_tab()  — CLI cheatsheet + snippet listbox with _active_snippets_map
├── _build_help_tab()
├── _build_context_menu() — right-click menu for per-project actions
├── Tray methods          — _setup_tray, _hide_to_tray, _show_from_tray, _quit_app
├── Data methods
│   ├── refresh()           — re-scans projects, rebuilds treeview
│   ├── _auto_refresh()     — 60s timer, skips if a proc is running
│   └── _has_scaffold()     — checks CLAUDE.md or BASIC_INSTRUCTIONS.md exists in a path
├── Command handlers (cmd_*)
│   ├── cmd_set_active / cmd_auto
│   ├── cmd_sync / cmd_sync_all / cmd_force_sync
│   ├── cmd_status / cmd_doctor
│   ├── cmd_git_log          — reads `git log + status` from selected project's own repo
│   ├── cmd_git_init         — right-click: git init + optional initial commit
│   ├── cmd_git_commit       — right-click: open GitCommitDialog
│   ├── cmd_open_folder      — os.startfile(path) → Windows Explorer
│   ├── cmd_open_editor      — shlex.split(editor_cmd) + path → Popen
│   ├── cmd_copy_path        — clipboard
│   ├── cmd_remove / cmd_scaffold / cmd_retrofit / cmd_settings
│   ├── cmd_shadow_links         — right-click: open ShadowLinksDialog for selected project
│   ├── cmd_assign_category      — right-click: open AssignCategoryDialog for selected project
│   ├── ► Git tab commands (cmd_git_push/pull/undo/set-remote/new-branch/switch/merge/delete/release/open-pr/merge-pr + cmd_github_setup) → GitTabController (see below)
│   ├── ► Snippet commands (_add_snippet / _edit_snippet / _delete_snippet / _on_snippet_saved) → SnippetsController (see below)
│   └── ► Ask tab UI → AskTabController (see below)
└── Worker helpers (App-owned)
    ├── _run()                   — generic tokensave CLI call (threaded, streaming); delegates _auto_commit_after_sync() for the post-sync commit; amends previous commit if last message was "chore: tokensave sync"
    ├── _run_capture()           — tokensave call returning (output, rc, elapsed); synchronous from thread
    ├── _shell_capture()         — generic shell call returning (output, rc); catches FileNotFoundError
    ├── _scaffold_project()      — wire CLAUDE.md → baseline (via the Retrofit planner) + optional tokensave init + Nuitka + git hook
    ├── _scaffold_nuitka_build() — copy nuitka-build.ps1/bat templates into a project folder
    ├── _do_retrofit()           — wire CLAUDE.md → baseline + index + Nuitka + shadow links + git hook
    ├── _do_shadow_links()       — generate hardlinks in background thread, optionally run sync after
    ├── _do_assign_category()    — write project_categories override to config, refresh tree
    ├── _do_git_commit()         — git reset → git add -- <selected_files> → git commit -m, background thread; commits only ticked files from GitCommitDialog
    ├── _on_project_select()     — <<TreeviewSelect>>: calls self._git.set_active_path() + self._git.refresh() if Git tab visible
    ├── _on_tab_changed()        — <<NotebookTabChanged>>: routes to self._ask_ctrl.on_tab_selected() or self._git.refresh()
    ├── _show_status_popup() / _format_status_msg()
    ├── _show_git_popup()        — Toplevel with scrollable monospace git output
    └── _log()                   — thread-safe coloured log append

GitTabController (standalone class, App._git)
    ├── __init__(notebook, cfg, get_path, on_log, on_shell, on_commit) — 4 explicit callbacks; no App back-ref; queue.Queue for worker→main-thread log drain
    ├── Public API: is_visible() / refresh() / set_active_path(path) / has_path()
    ├── _poll_log_queue()        — drains entire (msg, color) queue every 100 ms via self._tab.after(); inner try/except prevents loop death on bad log lines
    ├── _build_git_tab() → _build_git_header() / _build_git_status_pane(mid) / _build_git_action_bar() / _build_git_diff_pane()
    ├── cmd_git_push / cmd_git_pull — push/pull with GIT_TERMINAL_PROMPT=0 + auth error handling
    ├── cmd_git_undo_commit       — git reset --soft HEAD~1 with confirmation
    ├── cmd_git_set_remote / _do_git_set_remote — SetRemoteDialog; git remote add/set-url
    ├── cmd_git_new_branch / _do_git_new_branch — NewBranchDialog; git checkout -b or git branch
    ├── cmd_git_switch_branch / _do_git_switch_branch — SwitchBranchDialog; git checkout with dirty-tree guard
    ├── cmd_git_merge             — branch picker; git merge --no-edit; conflict + dirty-tree handling
    ├── cmd_git_delete_branch / _confirm_branch_delete / _do_delete_branch — safe/force delete with extracted confirm + remote-delete prompt helpers
    ├── cmd_github_setup          — GitHubSetupDialog for current/selected project
    ├── cmd_git_open_pr / cmd_git_merge_pr / _show_merge_pr_dialog / _do_merge_pr / _post_merge_pr_sync
    ├── cmd_git_release           — pre-flight dirty-tree check then opens ReleaseWizardDialog (a drafting workflow opens ReleaseRunDialog instead, with no dirty-tree check)
    ├── _git_refresh()           — background fetch of branch/remote/status/log; calls _git_update_ui
    ├── _git_update_ui()         — main-thread update of all Git tab widgets + button states
    ├── _git_show_diff()         — render diff into Text widget with colour tags (capped at 2000 lines)
    ├── _on_git_status_select()  — click file in status listbox → fetch + show diff
    └── _git_begin_op() / _git_end_op() — disable/enable all Git tab buttons during in-flight operations

SnippetsController (standalone class, App._snippets_ctrl)
    ├── Reference tab snippet list: _refresh_snippet_list() + _add_snippet / _edit_snippet / _delete_snippet / _reset_snippet / _on_snippet_saved
    ├── Built-in catalogue lives in src/prompts.py (immutable ROM). User edits
    │   layer on top via cfg.raw["builtin_snippet_overrides"] (RAM overlay) —
    │   Reset just pops the override key, defaults are never destructively
    │   modified. Saving an empty override body is treated as an implicit
    │   reset (pops the key rather than persisting an empty string).
    ├── Placeholder substitution: snippets may contain [[double-bracket]]
    │   tokens (single [brackets] are reserved for markdown links and
    │   footnote refs). Selecting a snippet renders Label+Entry pairs in
    │   a 2-column grid below the preview; Copy substitutes filled values.
    │   Empty fields leave [[token]] as literal text in the clipboard.
    │   Pure helpers _extract_placeholders / _substitute_placeholders sit
    │   at module scope so they're unit-testable without a Tk root.
    └── Layout-jitter prevention: action buttons are packed side=tk.BOTTOM
        FIRST, then placeholder frame, then preview last with expand=True.
        Result: adding/removing placeholder fields shrinks/grows the preview
        but never moves the Copy/Edit/Reset/Delete row Y-coordinate.

AskTabController (standalone class, App._ask_ctrl)
    ├── 🤖 Ask tab: chat log Text, Send/Stop/Clear controls, _ask_messages conversation history
    └── on_tab_selected() — called by App._on_tab_changed when Ask tab gains focus

RetrofitDialog (tk.Toplevel)     — modal: checkboxes: tokensave rules / AGENTS.md / Cursor rule / Nuitka build / shadow links / auto-commit hook
ScaffoldDialog (tk.Toplevel)     — modal: checkboxes: Claude instructions / tokensave init / Nuitka build / auto-commit hook / live-driver template
SettingsDialog (tk.Toplevel)      — modal: edit manager-config.json; search roots as labeled two-column Treeview; auto-commit toggle; "AI commit messages" section with provider/model/api-key/base-URL fields + Anthropic/LM Studio/Ollama preset buttons. Content wrapped in a `Canvas + body Frame` with vertical scrollbar (mousewheel-bound on canvas AND body) so the growing dialog scrolls when its natural height exceeds the window. Save/Cancel buttons packed on `self` (NOT body) so they stay anchored at the bottom outside the scroll area. Resizable, 760×700 default, 640×500 minsize
SnippetEditDialog (tk.Toplevel)  — modal: title + body for adding or editing a user-defined prompt snippet
ShadowLinksDialog (tk.Toplevel)  — modal: editable extension/name map + sync toggle; right-click 🔗 Shadow Links…
AssignCategoryDialog (tk.Toplevel)  — modal: category + sub-category comboboxes with existing values; right-click 📁 Assign Category…
SetRemoteDialog (tk.Toplevel)     — modal: GitHub URL entry with beginner-friendly step-by-step instructions
NewBranchDialog (tk.Toplevel)     — modal: branch name entry + "switch immediately" checkbox
SwitchBranchDialog (tk.Toplevel)  — modal: listbox of local branches; double-click to switch; static pick() helper reused for delete + merge picker flows. Important calling convention: pick()'s signature is `(parent, title, branches, parent_widget=None)` — pass `parent_widget=self` for the centering anchor, NOT `parent=self` (the latter collides with the positional first arg and raises TypeError, which Tk silently swallows on button callbacks → dead button)
GitCommitDialog (tk.Toplevel)     — modal: per-file checklist of working-tree changes with colour-coded status badges (M/A/D/R/?/!) + Select All / None / Modified Only quick-pick buttons + commit message entry with multi-strategy auto-suggest (💡 Suggest button that re-runs the orchestrator scoped to the currently-ticked files); callback signature `(path, message, selected_files: list[str])`. Right-click → 📝 Git Commit… or Git tab → Commit…. Initial selection covers only the FIRST LINE of the suggestion so the AI/CHANGELOG-derived body survives the user typing a new subject
GitHubSetupDialog (tk.Toplevel)  — modal: step-by-step GitHub onboarding wizard. Step 1 saves git identity; Step 2 offers Sign in (primary) + Create account (secondary); Step 3 opens github.com/new; Step 4 sets remote URL; Step 5 first push. Separate Releases section shells out to `gh release create` when `shutil.which("gh")` returns a path. Scrollable canvas wraps the body Frame so it fits small windows. Opened by 🐙 GitHub… button in Git tab header.
AICodeReviewDialog (tk.Toplevel) — modal: Stage 1 AI Code Review. Split-pane with the project's `git diff HEAD` on top (green/red colour-coded) and a streaming AI review below. One `_call_llm` invocation with locked `_SYSTEM_PROMPT` class-constant. Tokens stream into the bottom pane via an `on_token` callback wrapped in worker-side batching (~50ms / 8 tokens) to avoid Tk event-loop saturation. Section-header colour tags (⚠/⚡/💡/ℹ) applied in a final pass when streaming ends. Stop button via `_review_token` mismatch (cancellation never orphans the worker — stale results just get discarded). Opened by right-click → 🔍 AI Code Review….
OllamaModelManagerDialog (tk.Toplevel) — modal: browse / pull / delete Ollama models without leaving the manager. Uses Ollama's NATIVE REST API (not the OpenAI-compatible /v1 surface): `GET /api/version` health check, `GET /api/tags` for installed models, `POST /api/show` per-model context-length, streaming `POST /api/pull` with live progress bar, `DELETE /api/delete`. Pull progress streams newline-delimited JSON via `_iter_json_lines`. Critical pattern: Cancel during pull explicitly closes the `HTTPResponse` object (not just `threading.Event.set()` — the worker is syscall-blocked inside `read()` and only socket close unblocks it). "Use for AI features" button pre-fills the parent SettingsDialog's provider/model/base-URL fields. Opened by Settings → AI → "🦙 Manage Ollama Models…".
MCPConfigDialog (tk.Toplevel) — modal: classify + edit `tokensave` MCP entries in BOTH Claude Desktop's config AND Claude Code's `~/.claude.json`. Header banner warns if Claude is currently running (via `_is_claude_running`) — Desktop rewrites its config file every 1–2 minutes with cached in-memory state, silently clobbering any edit applied while it's alive. Per-row diff display, per-row Apply button (separate confirmations, one per config), Re-detect, Open file, Skip-and-don't-warn-again (writes path to `manager-config.json` → `mcp_skip_warnings` list which `_check_config` honours). Apply uses backup-first via `shutil.copy2`. The Apply-refused path uses `messagebox.showerror` (red icon, reads as rejection — earlier showwarning was easy to dismiss without realising no write happened), logs a red `MCP Apply REFUSED:` line to the main OUTPUT pane, AND calls `self._render()` to refresh the row state. UWP-aware: `_resolve_desktop_cfg_path` globs `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\` and targets that when found. Opened by Settings → Integrations → "🔌 Manage MCP wiring…" OR auto-launched 800ms after manager startup if `_check_config` finds drift.
MergePRDialog (tk.Toplevel) — modal: pick an open GitHub PR + a merge strategy, then confirm. Treeview lists every open PR via `gh pr list --json number,title,headRefName,baseRefName,additions,deletions,author,url --limit 50`. Three strategy buttons (Merge commit / Squash and merge / Rebase and merge) map 1:1 to `gh pr merge`'s flags. Delete-source-branch checkbox (default on, matches GitHub web UI default). Single confirmation modal per merge attempt. Callback signature: `(path, pr_number, strategy, delete_branch, title)`. Opened by Git tab → "🐙 Merge PR…". Strategy buttons are gated until a row is selected. Post-merge: App's `_post_merge_pr_sync` auto-discovers the default branch via `git symbolic-ref refs/remotes/origin/HEAD --short`, switches local to it if needed, runs `git pull --ff-only`.
ReleaseWizardDialog (tk.Toplevel) — modal: full-featured release wizard. Six sections in a scrollable canvas: (1) version with last-tag detection + Patch/Minor/Major radios biased by commit content + free-text override; (2) auto-filled title; (3) auto-drafted release notes textarea grouped by conventional-commit prefix; (4) build step with `build.ps1` / `build.bat` auto-detect; (5) artefact preview showing dist contents + resolved zip name; (6) CHANGELOG.md sync checkbox. Publish runs `_publish_worker` (background thread) which passes a `_ReleaseCtx` dataclass (`tag`, `title`, `notes`, `zip_path`, `notes_file`, `staged_files`) through 8 `_pub_*` step methods in sequence: `_pub_build` → `_pub_zip` → `_pub_write_notes` → `_pub_patch_changelog` → `_pub_stage_commit` → `_pub_tag` → `_pub_push` → `_pub_gh_release`; cleanup and done are inlined at the end. Each step returns `bool` and calls `self._fail(msg)` on error with a copy-pasteable recovery command; `staged_files` uses `dataclasses.field(default_factory=list)` to prevent mutable-default cross-run contamination. The notes temp file is preserved on final-step failure so the user can retry `gh release create` without retyping notes. Opened by 📦 Release… on the Git tab. Pre-flight in `cmd_git_release` refuses if working tree is dirty beyond `CHANGELOG.md` (hands off to Git Commit dialog). When `readme.d/` has fragments, an extra `_pub_fold_readme` step runs FIRST (before `_pub_build`, because a build compiles README.md into Help): it folds them with `readme_fragments.apply_readme`, stages `README.md` and adds the `readme.d/` removals to `remove_files`, so `_pub_stage_commit` commits README, CHANGELOG and every `git rm` together; the step list is unchanged when there are none. The pre-flight (`unrelated_dirty_files`) accepts a changed `README.md` only while fragments are pending.
```

### Release-wizard helpers (module-level, pure)

All ten helpers live in the module-scope section between `_GITIGNORE_TEMPLATES` and `_STOP_HOOK_CMD`. They are unit-testable without instantiating any Tk widget — the wizard dialog is purely a UI shell around these:

| Helper | Purpose |
|---|---|
| `_last_release_tag(path) -> str \| None` | Wraps `git describe --tags --abbrev=0`; None on no tags |
| `_commits_since(path, ref) -> list[dict]` | `git log <ref>..HEAD --pretty=format:%H%x09%s%x09%b%x1f` parsed into `[{hash, subject, body}]`. Records separated by `\x1f`, fields by `\x09` — subject and body are never confused |
| `_classify_commits_for_changelog(commits) -> dict` | Subject-only regex (`_CONVENTIONAL_RE`) + body substring check for `BREAKING CHANGE:`. Skips `auto:` commits. Unknown prefixes fall into `Other`. Returns ordered dict of section → list[str] |
| `_bump_version(tag, kind)` | Semver-aware patch / minor / major bump; date-stamped fallback for non-semver inputs |
| `_suggest_bump_kind(commits)` | Picks bump radio default: any `!` or body BREAKING → major; any `feat` → minor; else patch |
| `_render_release_notes(version, date, sections, summary)` | Pure markdown rendering with the canonical `## [version] — date` header, optional summary paragraph, and `### Section` blocks. Single source of truth used by both the wizard textarea AND `_patch_changelog`'s replacement body |
| `_patch_changelog(path, version, date, notes_md)` | **Idempotent**: replaces existing `## [<version>]` block in place if found, else inserts below `## [Unreleased]`. Atomic write via `.tmp` + `os.replace`. Returns `(ok, status_msg)`; refuses to write if neither anchor nor existing section is present |
| `_zip_dist(dist_path, zip_path)` | Flat zip via `shutil.make_archive(root_dir=dist_path, base_dir=".")` — extracted files land at the archive root, not nested under `dist/`. Strips trailing `.zip` from the passed-in path before calling `make_archive` (which re-appends the format extension), so `foo.zip` stays `foo.zip`, never `foo.zip.zip`. Returns absolute path of created zip |
| `_git_tag(path, tag, message)` | Wraps `git tag -a <tag> -m <message>` — annotated tags so `git describe` works and so `git show <tag>` displays the release title |
| `_git_push_with_tags(path)` | `git push origin HEAD --follow-tags` — commits + the new annotated tag travel together in one network round-trip |

`_CONVENTIONAL_RE` and `_TYPE_TO_SECTION` are the canonical commit-prefix → section mapping. To add a new conventional-commit type (e.g. `revert:`), update both in lockstep — never duplicate the mapping inside the dialog.

### How the dist zip is produced and shipped

When the user clicks 🚀 Publish:

1. After the optional build step finishes, `_publish_worker` computes the zip path:
   ```python
   dist_dir = os.path.join(path, "dist")
   zip_name = f"{self._repo_name}-{tag}-windows.zip"
   zip_path = os.path.join(path, zip_name)
   ```
   For a project at `D:\foo\MyApp` releasing `v1.2.0`, that produces `D:\foo\MyApp\MyApp-v1.2.0-windows.zip` — **next to the repo root, NOT inside `dist/`**. This is intentional: the zip itself is a release artefact, not a build output, so it sits outside the build tree (and the repo's `.gitignore` patterns for `*-windows.zip` keep it out of commits).
2. `_zip_dist(dist_dir, zip_path)` is called. The helper:
   - Bails (returns None) if `dist/` is missing or empty — the wizard then surfaces "Zip step failed" and aborts before any tagging happens.
   - Otherwise calls `shutil.make_archive(base_name=base, format="zip", root_dir=dist_dir, base_dir=".")` where `base` is `zip_path` with any trailing `.zip` stripped.
   - The `root_dir` + `base_dir="."` combo flattens the archive: files inside `dist/` end up at the zip's root. Without these args the archive would contain `dist/tokensave-manager.exe` instead of `tokensave-manager.exe`, forcing users to extract through an extra folder.
3. The returned absolute path is passed as the last positional argument to `gh release create` so it gets uploaded as a release asset.
4. The zip stays on disk after publishing — it isn't deleted. The repo's `.gitignore` should include the matching pattern (`*-windows.zip` or similar) so it doesn't accidentally get committed by the next auto-commit Stop hook.

Contents of the zip are 1:1 whatever `dist/` holds after the build, which is controlled by the project's own `build.ps1` staging block. The wizard doesn't pick and choose — exclude things from the zip by excluding them from the build's output staging.

### UI structure

```
┌─ Header bar (active project badge) ────────────────────────┐
├─ ttk.Notebook ─────────────────────────────────────────────┤
│  ├─ Projects tab                                           │
│  │   ├─ Treeview (tree+headings: Category / Sub-category / Project rows)
│  ├─ Git tab                                                │
│  │   ├─ Header: project name, branch, remote, Set Remote, Refresh
│  │   ├─ Working tree Listbox + Recent commits Text (side by side)
│  │   ├─ Diff Text widget (colour-coded +/- lines, capped at 2000 lines)
│  │   └─ Action bar: Push, Pull, Commit, Undo Last Commit, New Branch, Switch Branch, Merge, Delete Branch, Open PR
│  │   │   Columns: Project (#0, tree col), active ★, path, last synced, scaffold ✔/—
│  │   │   └─ Right-click on project row → context menu (per-project actions)
│  │   │      Right-click on category/sub-category header → no menu
│  │   ├─ Hint: "Right-click any project for actions"
│  │   └─ Toolbar: + Scaffold | ⚙ Retrofit | ↺↺ Sync All | [Settings] [Refresh]
│  ├─ Reference tab                                          │
│  │   ├─ CLI cheatsheet (Text widget)
│  │   └─ Prompt snippets (Listbox + preview + Copy button + Add/Edit/Delete)
│  └─ Help tab                                               │
│      └─ Scrollable formatted text (operational guide)
├─ Separator ────────────────────────────────────────────────┤
└─ OUTPUT log panel (4-line Text, always visible) ───────────┘
```

### Module-level helpers

| Symbol | Purpose |
|--------|---------|
| `GIT_EXE` | Path to `git.exe` used by every git subprocess call. Initialised from `_cfg["git_exe"]` if set, otherwise via `_detect_git()`. Rebuilt in `_on_settings_saved()` when the Settings dialog changes the git path. |
| `_detect_git()` | Returns `shutil.which("git")` if found; falls back to common Windows install paths (`C:\Program Files\Git\cmd\git.exe`, `…\bin\git.exe`, x86 variants); final fallback is the bare string `"git"`. |
| `_GIT_ENV_NO_PROMPT` | `dict(os.environ, GIT_TERMINAL_PROMPT="0")`. Passed as `env=` for network git commands (push/pull) to prevent infinite hangs when GCM hasn't cached credentials yet. |
| `_is_auth_error(text)` | Pattern-match on push/pull output to decide whether to show the GCM-setup message vs a generic error. |
| `_suggest_commit_message(repo_path, status_text)` | **Multi-strategy orchestrator.** Chain order (highest-quality first): LLM → CHANGELOG.md staged bullets → diff content → file-name fallback. Implemented as a lambda table over four `_strat_*` module-level functions (`_strat_llm`, `_strat_changelog`, `_strat_diff`, `_strat_filenames`); the loop calls each in order, skips `None` returns, and passes the first hit to `_sanitize_commit_message`. Sanitize pipeline: `_strip_md` (promoted from inner fn) strips markdown formatting → `_escalate_commit_type` rewrites `chore:`/`docs:` subjects to `refactor:` when source files changed → subject truncated to 72 chars → `_normalize_commit_body` wraps paragraphs + bullet lists via `textwrap.fill`. Used by `GitCommitDialog` for initial fill and the 💡 Suggest button. |
| `_call_llm_for_commit_message(cfg, repo_path)` | Provider abstraction over Anthropic Messages API / OpenAI Chat Completions / OpenAI-compatible local servers (LM Studio, Ollama). Uses `urllib.request` (no extra dependency). MUST silent-fallback on every failure path — any exception, timeout, missing API key, sub-`min_diff_lines` diff, or empty response returns `None` and the orchestrator falls through to heuristics. Diff truncated to `max_diff_chars` (default 8000) for cost control. |
| `_pending_diff(repo_path, *paths)` | `git diff HEAD` (NOT `--cached`). Used by the orchestrator's CHANGELOG and diff-content strategies because the commit dialog generates suggestions BEFORE the user stages files — `--cached` would always return empty. Captures both staged and unstaged changes. |
| `_BASELINE_GITIGNORE` | Multi-line string written by `cmd_git_init` when no `.gitignore` exists. Covers Python cache, Nuitka build output, `.tokensave/`, virtual environments, `.claude/`, and `logs/`. |
| `_STOP_HOOK_CMD` + `_scaffold_git_hook(path)` | Merges a Claude Code Stop hook (`.claude/settings.json`) that auto-commits at the end of every Claude session. Idempotent — detects an existing `git add -A`-prefixed hook before appending. |
| `_Tooltip(widget, text)` | Hover-tooltip helper. 650 ms delay, auto-destroys on Leave/ButtonPress. Used on every Git tab button to give plain-English explanations to beginner users. |
| `_root_path(r)` / `_root_label(r)` | Normalise a `search_roots` entry — supports both bare strings and `{"path":…, "label":…}` dicts. |
| `_parse_git_status_v2(text)` | Pure function. Parses `git status --porcelain=v2 --branch` output into `{"dirty": bool, "ahead": int, "behind": int, "has_remote": bool}`. Used by the async Git column refresh. |
| `_format_git_status_cell(status, has_git)` | Pure function. Returns `(display_text, override_tag)` for the Projects-tab Git column. Encodes the icon vocabulary: ✓ / ● / ↑N / ↓N / ●↑N / — / …. |
| `_kick_off_git_status_refresh()` (App method) | Background-thread walk over `self.projects` that runs `git status --porcelain=v2 --branch` for each git project and updates the Treeview Git column via `_update_git_status_cell(piid, status)`. Mtime-cached per project on `.git/index` so unchanged projects are skipped. Only one refresh in flight at a time. |
| `_offer_commit_after_change(path, summary_label)` (App method) | After destructive manager ops (Ensure .gitignore, Shadow Links, Scaffold, Retrofit), checks `_is_git_repo` + `git status --porcelain` and offers a `messagebox.askyesno` → `_open_commit_dialog(path)` flow. Silent no-op when not a repo or working tree is clean. |
| `_open_commit_dialog(path)` (App method) | Path-explicit version of `cmd_git_commit`. Both `cmd_git_commit` (from Projects tab right-click) and `_offer_commit_after_change` delegate here. |
| `_git_op_in_flight` + `_git_begin_op()` / `_git_end_op()` (GitTabController method) | Locking pattern that disables every Git tab button during an in-flight operation. Honoured by `_git_update_ui()` so incidental refreshes don't bypass the lock. All git command methods wrap their workers with begin/end in a `try`/`finally`. |
| `_GITIGNORE_TEMPLATES` | Module-level dict mapping category name → list of patterns. The Baseline category is built from `_BASELINE_GITIGNORE` via `_baseline_patterns()` at module load (single source of truth). Used by `GitignoreDialog`'s template-inject buttons. |
| `_read_gitignore_lines(path)` / `_write_gitignore_lines(path, lines)` | Pure file-IO for the gitignore editor. Read returns `[]` if missing, uses `utf-8-sig` to tolerate PowerShell-written BOMs. Write is atomic (`.tmp` + rename) and always ends with a trailing newline. |
| `CODEGRAPH_EXE` | Path to the codegraph CLI (npm-installed). Resolved from `_cfg["codegraph_exe"] or _detect_codegraph()` at startup; rebuilt in `_on_settings_saved`. Empty string when not installed. |
| `_detect_codegraph()` / `_detect_npm()` | Windows-`.cmd`-first PATH probes. Both check `shutil.which("X.cmd")` before `shutil.which("X")` because npm-installed binaries are `.cmd` shims, not `.exe` files; `subprocess.run` with a bare `.cmd` raises `FileNotFoundError`. |
| `_is_codegraph_project(path)` | True iff `.codegraph/codegraph.db` exists in the project root. Mirrors `_is_git_repo` for codegraph. |
| `_is_local_git_repo(path)` | Strict local "is this folder a git repo root?" check using `os.path.exists(.git)`. Handles both standard repos and git worktrees (where `.git` is a flat pointer file, not a directory). Used by `_offer_commit_after_change` to avoid ghost-prompts when a project is nested inside an unrelated parent git repo. |
| `cmd_codegraph_init/sync/status/remove` (App methods) | Per-project lifecycle commands mirroring the tokensave equivalents. `init` uses `--index` to build the graph in one step. All four gated by `_require_codegraph_installed()`. |
| `_require_codegraph_installed()` (App method) | Parallel to `_require_tokensave`. Returns True iff `CODEGRAPH_EXE` is non-empty AND the file exists. Otherwise shows an install-nudge dialog that opens Settings and focuses the CodeGraph path entry. |
| `GitignoreDialog(tk.Toplevel)` | User-facing `.gitignore` editor. Opened via right-click → 📋 Manage .gitignore…. Canvas-backed scrollable Frame for per-row removal buttons; real-strikethrough font (`tkfont.Font(overstrike=1)`) for marked-removed rows; template inject buttons (push, not stateful); custom-entry field with sanity check; live Pending changes Text widget. Save → `_write_gitignore_lines` → `_offer_commit_after_change`. |

### Helpers added in this cycle ([Unreleased])

| Symbol | Purpose |
|--------|---------|
| `instructions_posture.read_posture(roots, cfg)` / `read_project(...)` | Whether each project's Claude instruction chain resolves. Splits `carriage` (what the files declare) from `reach` (what the chain from `CLAUDE.md` arrives at) — the pair whose conflation hid eleven orphaned `BASIC_INSTRUCTIONS.md` files. Bounded include walk (depth 8 / 32 files / 2 MB, ancestry-based cycle detection); the permitted target boundary is the project subtree **or the configured `template_dir`**, because the shared baseline lives outside every project by design. Pure apart from `read_posture`. |
| `instructions_posture.parse_baseline_target(line)` | Runs the directive parser over `cfg.baseline_include_line` itself, so a malformed configured baseline is `UNKNOWN` rather than making every project look stale. |
| `instructions_wiring.plan_wiring(posture)` / `apply_wiring(...)` | The one writer. Writes `CLAUDE.md → @project-baseline.md` (the project's copy) for a project with no `BASIC_INSTRUCTIONS.md`, and the older `CLAUDE.md → @BASIC_INSTRUCTIONS.md → @project-baseline.md` only where a BASIC file already exists: `WRITE_COPY` / `REFRESH_COPY` / `LOCALIZE`. A resolving external include is localized **even when approved**, because a committed machine path breaks other checkouts and worktrees. Every `LOCALIZE` carries the exact directive and line it was planned from and all of them are checked before ANY write; copy steps always run before a repoint, whatever order a plan lists them in. Repairs only those two topologies even though the classifier resolves a general graph — resolving broadly is what stops the panel "fixing" a project that already works through its own valid chain. Never deletes, never rewrites authored prose, refuses on duplicate directives. Reads with `newline=""` so a one-line insert cannot silently convert a CRLF file. |
| `dialogs/instructions_split.SplitProposalDialog` | The offer, on the row it applies to. Per project and never bulk: moving a lesson log is a large editorial change to a file a person wrote. Every section is listed with its byte cost and a tick, and **nothing is ticked on open**: the budget guesses a tail, which was wrong on three of the four real files it met — once selecting an operational section — and a pre-ticked box reads as a recommendation. `Suggest from budget` offers the guess on request. Recompute is live (18 ms on the 954 KB file). Two guards are mutation-tested — building the proposal writes nothing, and applying writes exactly the two files it represented. A refusal is a sentence beside the button, never only a greyed control. |
| `instructions_split.compute_split(text, ...)` / `apply_split(...)` | Moves an append-only lesson log out of the always-loaded file, leaving an index. The boundary is **proposed, never decided** — ALL-CAPS headings are 81% / 34% / 0% of the three oversized projects’ sections and all three are logs, so casing is a project ritual rather than a rule. Pure compute returns the complete new contents of BOTH files; `apply_split` refuses if the source’s sha256 moved since (two targets have live agents appending), refuses to overwrite an existing target, and writes the target first so a failure leaves the project untouched. Directive detection is delegated to `instructions_posture.scan_text`, and the newline to `instructions_wiring.dominant_newline`. The sections to move are an explicit `move_indices` set rather than a boundary, because *“the tail is the log”* was falsified by two of the three projects it was written for; the index renders **where the moved run was**, so the surviving document still reads in order. Sections are a **two-level tree** — `##` is not the unit of a lesson, and one project keeps a 64,030 B operational section holding twenty `###` ones — so a subsection moves alone, a parent carries its children, and a `###` whose parent stays is filed under a `## From:` heading in the target. A second split merges into the index the first wrote and appends to the existing target under a **second** digest guard; appending is offered only for a target this module wrote. |
| `install_identity.read_identity(raw, base_dir)` / `read_ownership(projects, here)` | **Two questions, never conflated.** *Where am I* — `FIRST_RUN`/`SAME`/`MOVED` from the recorded `install_dir`; no record is deliberately **not** a move. *Who owns the fleet* — `OWNED_HERE`/`OWNED_ELSEWHERE`/`SPLIT`/`UNOWNED`, derived from the projects and computed only over those that reach a baseline. `SAME` + `OWNED_ELSEWHERE` is a state, never an instruction: taking ownership from another install is an operation somebody invokes. `SPLIT` carries per-owner canonical paths and counts. Identity is **lexical** (reuses `instructions_posture.canonical`), so a junction reads as a different install — an intentional invariant, tested as the contract. |
| `install_identity.relocatable_updates(raw, identity)` | What a move invalidated. **Allowlist AND containment**, and the allowlist is `("template_dir",)` — everything else in the config points at software installed elsewhere or is user data. `search_roots` is why containment alone is not enough: a root can live inside the Manager's folder. |
| `install_identity.relocation_plan(...)` / `baseline_facts(path)` | Combines both questions into what may be offered, and refuses bulk repair for `SPLIT`, `UNOWNED` or any non-resolving project — otherwise one action silently fixes half a fleet. Carries path, size, mtime **and a content hash** for both baselines, because two different ones must not look equivalent to somebody reading a date and a byte count. Reports the difference; invents no version order. |
| `ignore_alignment.read_facts(root, git, rels)` / `decide(pairs, facts)` / `align(root, git, pairs)` | **Invariant:** a Manager-written companion that exists has the git visibility of the file that refers to it (`companions_of`: `BASIC_INSTRUCTIONS.md` ← `CLAUDE.md`, `project-baseline.md` ← the file with the live directive, `docs/LESSONS.md` ← `CLAUDE.md` only when it exists). **Facts are git's:** repo `REPO` / `NOT_OWN_REPO` / `NO_REPO` / `UNKNOWN(reason)` from `rev-parse --show-toplevel`; per path `TRACKED` / `LOCAL` (ignored) / `OPEN` / `UNKNOWN(reason)` from `ls-files` (literal pathspecs) and `check-ignore --stdin` (which rejects `GIT_LITERAL_PATHSPECS` with exit 128, measured), plus filesystem `EXISTS` / `MISSING` / `UNREADABLE` / `ESCAPES`. Every requested path gets a state; one git omitted is `OPEN` only after two clean exits. **`decide` is pure** and acts only on `LOCAL` referrer + `OPEN` existing companion; a tracked companion (untrack) and an ignored companion under a visible referrer (un-ignore) are notes. **`align`** re-reads before writing (the scan is never authorization), repeats to a fixed point for a two-deep chain, writes via `gitignore.ensure_pattern`, and reports what git confirms afterwards. Called by `apply_to_project(git_exe=)`, the split dialog and Retrofit. |
| `baseline_copy.read_copy(path)` / `classify_copy(facts, template_sha)` / `write_copy(root, template, expect)` | A project's committed `project-baseline.md`. **Why it exists:** Claude Code loaded no absolute baseline include on this machine — an include outside the project needs a per-project approval the desktop app never asks for, and an include spelled with a backslash or an unescaped space is not parsed at all (canaries, 2026-09-13). Line one is a strict header recording the sha256 of the template body; every hash is `sha256(lf(text))`, so a CRLF checkout is never "edited". `read_copy` reads one file and knows nothing of the template; `classify_copy` compares: `ABSENT` / `CURRENT` / `OUTDATED` / `EDITED` / `INVALID` (a header that starts like ours and does not parse — never confused with a person's file) / `UNMANAGED` / `UNREADABLE`. `write_copy` replaces only `ABSENT` or `OUTDATED`, re-reads before writing, verifies after, and writes nothing when the copy is already current. |
| `instructions_posture.delivery_of(scan, root, projects)` / `claude_code_parses(raw)` | Will Claude Code load the chain — an **observed** fact, never a Manager invariant. Strongest first: `UNPARSEABLE` (a directive on the chain has a backslash or unescaped space), then containment by `realpath` (Claude Code resolves a junction before deciding, so a junction to outside is outside), then the project record's `hasClaudeMdExternalIncludesApproved` → `EXTERNAL_APPROVED` / `EXTERNAL_BLOCKED`. Unreadable config or an unresolvable path is `UNKNOWN`, never blocked. `ProjectInstructions.healthy` is `RESOLVED` + `IN_PROJECT` and is the only state a panel renders green. `reached_baseline` stays the reached PATH; `baseline_match` (`MATCH` / `MISMATCH` / `UNKNOWN`) is the content fact and `baseline_source` is what ownership groups by, so a localized fleet is not N owners of itself. **Health ordering:** in-project + current copy healthy › outdated copy (Update copy) › external approved (works here only, Localize) › external blocked / unparseable (loads nothing, Localize) › edited / invalid / unmanaged root file (a person decides) › unknown. |
| `mcp_projects.resolve_project_record(root, projects)` / `external_includes_approved(record)` | The ONE forward-slash matching rule for a `~/.claude.json` project record, shared by trust and external-include approval so the two can never pick different records. `project_trust_state` is a thin reader over it. |
| `instructions_wiring.apply_to_project(...)` | Re-read, re-plan, write, re-read, for ONE project. Returns a structured `ApplyOutcome` whose sentence **derives from** the outcome — `SKIPPED_STATE_CHANGED` and `SKIPPED_BLOCKED` are separate members, because the safety net doing its job is not a refusal. Lives here rather than in a dialog so the fleet panel and the relocation share one implementation of the recompute. |
| `dialogs/relocate.RelocateDialog` | One action for "this installation moved". Writes nothing of its own — config through `cfg`, projects through `apply_to_project`. **Config first**, because `baseline_include_line` is derived from `template_dir` and the other order writes the old path into every project. Never applies to the fleet automatically. |
| `instructions_split.textual_mentions(entries, stats, ...)` / `scan_mentions(root)` | What else in the repository names the file a split is about to empty. A **textual-occurrence detector** and explicitly not a dependency graph — `see X`, `# X` and `path = "X"` are identical to it. Matches a path *token*, so `CLAUDE.md.bak` and `MY_CLAUDE.md` are other files. Sorts before capping, because filesystem order is not stable and an unsorted cap reports a different number each run; the sort takes a `_walk` seam since a real filesystem already returns small directories in name order. Capped / unreadable / oversize are three separate fields and none of them means "no mention" — any of them makes the count a **lower bound**. |
| `headless_analyzers.run_all(root, cfg)` / `run(spec, ...)` | ruff / pyright / markdownlint as **one capability table**, rows not branches (project rule D2). Probe order, argv, output stream and severity policy all differ per row, which is what the table earns its keep on: markdownlint writes findings to **stderr** while stdout carries a banner, and pyright is 0-based where ruff is 1-based. Availability is four states — a tool that is absent, or that ran and failed, is never a pass. `--no-cache` on ruff is what keeps `analyze` PURE_READ. |
| `headless_analyzers.ruff_severity(code)` | The Manager’s severity policy for ruff, tested apart from the parser. ruff’s own `severity` field said `"error"` for 1,812 rows out of 1,812 on `src/`, so it carries no information; pyright’s does vary with configuration and IS forwarded. That contrast is why severity belongs to the row. |
| `observations.read_snapshot(root)` / `merge_rows(reports)` | Diagnostics the Manager **receives already rendered** (the editor’s Problems panel), in their own envelope with their own schema version. Each source carries population + as-of + read status; `analyzed_files` is three-valued and stays `None` for the editor because `getDiagnostics()` cannot enumerate what was analysed. No public API returns a combined count. |
| `observations.compute_report(doc)` / `schema_problem(doc)` | Validation on read: an **absent** schema version is refused as "not an envelope" (the `undefined > 1` trap `cli.ts` already paid for), a newer one is refused outright and never partially parsed, and a 0 coordinate is rejected because the envelope is 1-based everywhere. |
| `install_analyzers.install/update/uninstall(spec)` | How an analyzer is OBTAINED, kept apart from how it is run. One table of package managers described by their verbs (`npm install -g {pkg}`, `uv tool install {pkg}`), so a row declares `installer` + `package` and nothing branches on a vendor. **ruff is not on npm** — the package of that name there is an unrelated coroutine library — so it comes from PyPI via uv, the route PyScope already uses. A missing package manager refuses before spawning and returns the command to run. |
| `doctor_rules.audit_instructions(project_path, ...)` | Warn-only Doctor notes. `UNKNOWN` is reported as "could not determine", never as an absence; size notes name a cost, not a fault. Thresholds evaluated on bytes. |
| `_call_llm(cfg, system_prompt, user_prompt, max_tokens=1500, timeout=None, on_token=None)` | Generalised from the commit-message-specific helper. Returns `str \| None`. New `on_token` parameter enables streaming: when provided, sends `"stream": true` to the provider and calls `on_token(delta)` for each text chunk. Anthropic + OpenAI-compatible streaming both supported via byte-aligned `_iter_sse_events` SSE parser. The streaming path still returns the accumulated full text at end-of-stream for callers that use the return value. Used by `AICodeReviewDialog._start_review` (streaming) and `_call_llm_for_commit_message` (non-streaming). |
| `_iter_sse_events(response)` | Module-level generator. Accumulates raw bytes from an `HTTPResponse` in a `bytearray`, splits on `\n` (CRLF tolerant), yields each `data: ...` payload. Handles mid-line network fragmentation correctly — `readline()` doesn't work reliably here because the SSE stream isn't always newline-terminated at network-buffer boundaries. |
| `_iter_json_lines(response)` | Same idea as `_iter_sse_events` but for Ollama's `/api/pull` newline-delimited JSON output (no `data:` prefix). |
| `_TOKENSAVE_UPDATE_RE` | Regex matching `Update available: vX.Y.Z → vA.B.C` lines in tokensave sync output. Used by `_run`'s line-by-line parser to detect when a newer tokensave release is available and populate `App._tokensave_available_version`. Accepts Unicode `→` and ASCII `->`/`=>` arrows. |
| `_version_lt(a, b) -> bool` | Module-level numeric-tuple version comparator. Splits on `.`, pads to equal length, compares tuple-wise. Falls back to string compare on parse failure. Used by `App._check_tokensave_updates` to decide if a GitHub-reported latest tag is newer than the installed version. |
| `_MCP_DESKTOP_CFG_PATH` / `_MCP_CODE_CFG_PATH` | Module-level constants for the two Claude MCP config files. Desktop path is computed via `_resolve_desktop_cfg_path()`. |
| `_resolve_desktop_cfg_path()` | UWP-aware: globs `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\claude_desktop_config.json` first and returns the most-recently-touched candidate. Falls back to the traditional `%APPDATA%\Claude\claude_desktop_config.json` if no UWP install detected. Critical for Microsoft Store / packaged Claude installs where the two paths resolve to DIFFERENT physical files depending on caller context — see `docs/MCP_INTEGRATION_GOTCHAS.md`. |
| `_canonical_mcp_entry()` | Returns the dict shape the manager wants every Claude config to have — `pythonw.exe + tokensave-wrapper.py` in source mode, `tokensave-wrapper.exe` in bundled mode. Sources `python_exe` from `manager-config.json`. |
| `_classify_mcp_entry(cfg_path)` | Pure inspector that returns `{state, label, issue, current, proposed, cfg_path}`. Label-aware: for Claude Code (`.claude.json` paths), treats `tokensave.exe serve` (no hardcoded `-p`) as `state="ok"` because that's the canonical shape `tokensave install --agent claude` writes and `tokensave doctor` blesses. For Claude Desktop, requires wrapper-routed (Desktop's long-lived MCP server can't re-auto-detect per spawn). Hardcoded `-p` flagged in both. |
| `_apply_mcp_fix(cfg_path, entry)` | Writes a new `tokensave` entry into the given JSON config, backup-first via `shutil.copy2(..., f"{path}.backup.{int(time.time()*1000)}")`. Preserves all other `mcpServers` entries verbatim. Returns `(ok, msg)`. Creates parent dirs if needed; tolerates the case where the file doesn't exist yet (creates a fresh one with just the tokensave entry). |
| `_is_claude_running()` | Uses `tasklist /FO CSV /NH` to detect running `claude.exe` and `claude-code.exe` processes. Returns `{"desktop": bool, "code": bool, "pids": [...]}`. Best-effort (silent failure on tasklist error). Used by `MCPConfigDialog._apply` to refuse writing over running Claude (whose preferences-save loop would silently clobber the edit). |
| `App._probe_tokensave_version()` | At App startup: runs `tokensave --version` on a daemon thread, parses the version string, stores in `self._tokensave_current_version`. Also kicks off `_check_tokensave_updates` for the initial check. |
| `App._tokensave_update_poll_loop()` | Daemon thread that calls `_check_tokensave_updates` once per `tokensave_update_poll_hours` (default 1.0, floor 0.25). Polls GitHub's releases API for the latest tag, compares with installed via `_version_lt`, populates `_tokensave_available_version` if newer. Logs a peach hint on fresh-discovery transitions (skips re-confirms). |
| `App._check_tokensave_updates()` | Single-shot check: hits `api.github.com/repos/tokensave-dev/tokensave-cli/releases/latest`, extracts tag, compares with `_tokensave_current_version`. Silent on offline/rate-limited. |
| `helpers.housekeeping.parse_stale_entries(transcript)` | **Canonical** parser for `tokensave doctor`'s `! N stale project(s) in global DB` block (accepts `•`, `*`, `-` bullets). Opening the block requires a **count** — the healthy-system line `✔ No stale projects in global DB` contains both "stale project" and "global DB", so a substring test enters the block on a clean run and misreads later bullets. Used by both the Doctor purge-offer flow and the Housekeeping dialog; the older `DoctorController._extract_stale_paths` copy was removed so the two cannot drift. |
| `App._offer_doctor_purge(path, stale_paths)` | Pops a confirmation modal listing stale entries; on yes, calls `_run_doctor_purge` which re-invokes doctor with `y\ny\ny\ny\ny\n` piped to stdin. The piped-stdin approach often fails (tokensave's prompt uses `is_terminal()` — a real TTY check). Auto-detection: a third silent run checks whether stale entries are still present; if so, offers a follow-up `_offer_doctor_in_cmd` dialog that spawns `cmd.exe /k ""<tokensave>" doctor"` in a NEW console window (CREATE_NEW_CONSOLE flag) where the user can answer the TTY prompt for real. |

### Dialog classes added in this cycle ([Unreleased])

| Class | Purpose | Opened from |
|---|---|---|
| `InstructionsDialog` (`dialogs/instructions_overview.py`) | Fleet view of instruction-chain reachability. Badge read from `reach`, `carriage` shown beside it, and the whole state distribution rather than a single count. Two bulk actions kept apart by blast radius; the executor re-reads each project immediately before and after writing and reports per-project outcomes with `changed_files`. Carries an on-screen line stating the Manager verifies files, not a live Claude session. | Projects tab right-click → 📄 Instructions… |
| Run Checks analyzer rows (`dialogs/checks_dialog.py`) | ruff / pyright / markdownlint, unticked by default. These rows answer a **row state** rather than a boolean, because "not installed" and "ran and crashed" are neither a pass nor a fail — `_check_analyzer`. | Projects tab right-click → ✓ Run checks… |
| `AICodeReviewDialog` | Stage 1 AI Code Review — diff + streaming severity-coloured review | Right-click → 🔍 AI Code Review… |
| `OllamaModelManagerDialog` | Browse / pull / delete Ollama models via native REST API | Settings → AI → 🦙 Manage Ollama Models… |
| `MCPConfigDialog` | Classify + edit tokensave MCP entries in both Claude configs | Settings → Integrations → 🔌 Manage MCP wiring… (or auto-launched at startup if drift detected) |
| `MergePRDialog` | Pick an open GitHub PR + merge strategy, then confirm | Git tab → 🐙 Merge PR… |

### AskTab — Stage 2 agent chat (not a class)

The 🤖 Ask tab is built as methods on the `App` class (`_build_ask_tab`, `_ask_send`, `_ask_stop`, `_ask_clear`, `_ask_append`, `_ask_refresh_header`, `_ask_set_intro`) rather than a separate dialog because the chat log + input row + status line all live inside the notebook tab directly. State: `self._ask_messages` (the running message history), `self._ask_stop_event` (current `threading.Event` for cancellation), `self._ask_thread` (worker thread reference), `self._ask_path` (currently-selected project — synced from the Projects tab selection in `_on_tab_changed`). The agent itself lives in `src/agent.py` (`LocalAgent`); the tools live in `src/agent_tools.py` (`build_tools(project_path, tokensave_exe)`). See `docs/AGENT_ARCHITECTURE.md` for the full design rationale.

### Configuration (`manager-config.json`)

All machine-specific values live in `manager-config.json` at the project root.
Loaded at startup by both `app.py` (via `ManagerConfig.load()` → `helpers/config.py::_load_config()`) and `tokensave-wrapper.py` (directly via `_load_config()`).
Read with `encoding="utf-8-sig"` to silently strip any UTF-8 BOM that PowerShell may have written.
Editable through the Settings dialog without touching JSON directly.

| Key | Purpose |
|-----|---------|
| `tokensave_exe` | Path to tokensave.exe |
| `template_dir` | Path to the `templates/` directory (blank = auto-detect as `<exe-dir>\templates\`) |
| `editor_cmd` | Editor launch command, e.g. `code` or `code --new-window` (parsed via `shlex.split`) |
| `python_exe` | pythonw.exe path (preserved in JSON; no longer shown in Settings UI) |
| `git_exe` | Optional path to `git.exe`. Blank = auto-detect (`shutil.which` → common Windows install paths → bare `"git"`). Settings dialog gives Browse / Auto-detect / Verify (`git --version`) controls. |
| `search_roots` | List of `str \| {"path": str, "label": str}` — scanned for tokensave projects; each root's label is its category header in the Treeview. Bare strings are backward-compatible (label defaults to `basename`). |
| `project_categories` | Dict mapping project path → `{"category": str, "subcategory"?: str}` — per-project override of the root's category label. Edit via right-click → 📁 Assign Category…. |
| `user_snippets` | List of `{"title": str, "text": str}` — user-defined prompt snippets |
| `auto_commit_after_sync` | Boolean. If true, `_run()` runs `git add -A + git commit -m "chore: tokensave sync"` after every successful sync on a git-repo project. If the previous commit was the same message, it's amended (`commit --amend --no-edit`) to avoid history pile-up. |
| `commit_message_llm` | Dict. AI-commit-message + general LLM settings. Keys: `enabled` (bool), `provider` (str — `anthropic`/`openai`/`openai_compatible`/`ollama`), `model` (str), `api_key_env` (str — env var name), `base_url` (str — for OpenAI-compatible local servers), `min_diff_lines` (int — default 30), `max_diff_chars` (int — default 24000), `timeout_seconds` (int — default 90), `use_for_sync_autocommit` (bool), `num_ctx` (int — Ollama context window, default 32768, only Ollama). The agent in `src/agent.py` reads this whole dict. |
| `mcp_skip_warnings` | List of absolute file paths. Each path corresponds to an MCP config file (`claude_desktop_config.json` or `.claude.json`) the user has chosen NOT to be warned about further. `_check_config` honours this list to keep the startup banner silent for explicitly-dismissed configs. Managed via `MCPConfigDialog`'s Skip button. |
| `tokensave_update_poll_hours` | Float, default 1.0 (min 0.25). How often the daemon background poller hits the GitHub releases API to check for tokensave updates. Tunable to balance freshness against GitHub API rate limits (60/hr unauthenticated). |
| `ask_tab_llm` | Dict. Ask tab AI backend settings (Roadmap-6). Same shape as `commit_message_llm` (provider, model, api_key_env, base_url, etc.) plus `claude_cli` as a valid provider. Falls back to `commit_message_llm` when key absent (migration path). Configured via Settings → AI → "Ask Tab AI" section. When provider is `claude_cli`, api_key_env + base_url fields are disabled. |

### Nuitka onefile path resolution

Under `--onefile`, `__file__` resolves into a temp extraction directory, not the exe's location.
Both `.py` source files resolve the base directory via the `NUITKA_ONEFILE_PARENT` env var:

```python
if os.environ.get("NUITKA_ONEFILE_PARENT"):
    _BASE_DIR = os.path.dirname(os.path.abspath(os.environ["NUITKA_ONEFILE_PARENT"]))
else:
    _BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
```

`_BASE_DIR` is then used for config, logs, templates, and guide file lookups.

---

## Data Flow

### Project discovery (`find_projects`)
```
for each root in SEARCH_ROOTS (from _cfg):
    rpath  = _root_path(root)   — supports both str and {"path":…,"label":…}
    rlabel = _root_label(root)  — basename fallback if label not set
    os.walk(rpath) depth-limited to MAX_DEPTH, skipping SKIP_DIRS
        if .tokensave/tokensave.db exists:
            append {path, name, db, mtime, root_label=rlabel}
sort by db mtime (most recently synced first)
```
Only folders with an initialised tokensave index appear in the list.

`refresh()` then groups results by `(category, subcategory)` — category comes from
`project_categories[path]` override if set, otherwise from the project's `root_label`.
Category/sub-category header rows are inserted as non-selectable parent nodes in the
Treeview; project rows use `iid="proj:<path>"` so `_selected_path()` can guard against
header-row clicks.

### Active project pin
```
Set as Active  →  write path to DESKTOP_PROJECT_FILE
Auto-detect    →  delete DESKTOP_PROJECT_FILE
Restart Claude Desktop  →  tokensave-wrapper.py reads pin (or auto-selects)
                            →  spawns: tokensave.exe serve -p <path>
```
The last two lines apply only while Claude Desktop still defines a `tokensave`
MCP server. After the Roadmap-11 retirement migration the pin picks the
manager's **default project** and decides nothing about which graph any Claude
Code session is served — each one reads its own project's `.mcp.json`. The
header badge distinguishes the two states (`pinned · serves MCP` versus
`manager default`), and `helpers/project_discovery` still consumes the pin, so
it is narrowed rather than obsolete.

### tokensave CLI calls (`_run`)
```
Right-click → cmd_*() validates selection
  → _run(["sync"], cwd=path, label=name)
      → threading.Thread(daemon=True)
          → subprocess.Popen([TOKENSAVE] + args, cwd=cwd, stdout=PIPE, ...)
          → stream stdout lines → self.after(0, _log)   [thread-safe]
          → proc.wait()
          → self.after(0, self.refresh)
```
All CLI calls are non-blocking. The GUI stays responsive during indexing.
`CREATE_NO_WINDOW = 0x08000000` suppresses console windows on Windows.

### Scaffold flow
```
+ Scaffold button
  → filedialog.askdirectory()
  → ScaffoldDialog (modal: checkboxes for Claude instructions + init + Nuitka build files)
      → Apply: _scaffold_project(path, create_bi, run_init, scaffold_nuitka)
          → wire CLAUDE.md → project-baseline.md synchronously (if checked)
          → _scaffold_nuitka_build(path) synchronously (if checked)
              → copy nuitka-build.ps1.template → build.ps1 (fills [PROJECT_NAME])
              → copy nuitka-build.bat.template → build.bat
          → if run_init: _insert_pending_row() + worker thread → _run(["init"], ...)
```

### Retrofit flow
```
⚙ Retrofit Existing button  (also available via right-click → ⚙ Retrofit…)
  → filedialog.askdirectory()
  → RetrofitDialog (modal: checkboxes for tokensave rules + Nuitka + shadow links)
      → Apply: _do_retrofit(path, add_tokensave, add_nuitka, add_shadow_links, shadow_ext_map, ...)
          → worker thread:
              → if add_tokensave: instructions_posture.read_project()
                                 → instructions_wiring.plan_wiring()   (pure)
                                 → apply_wiring() — wires CLAUDE.md → @project-baseline.md
                                   (or keeps an existing BASIC_INSTRUCTIONS.md chain), or
                                   repoints a stale include. Refuses rather than guesses;
                                   never deletes.
                            → if add_nuitka: _scaffold_nuitka_build(path)
              → if add_shadow_links: generate_shadow_links(path, shadow_ext_map) + update_gitignore_for_shadows
              → self.after(0, messagebox.showinfo("summary"))
```

### Shadow links flow
```
Right-click → 🔗 Shadow Links…
  → ShadowLinksDialog (editable map text + sync toggle)
      → Apply: _do_shadow_links(path, ext_map, run_sync)
          → worker thread:
              → generate_shadow_links(path, ext_map)   — creates NTFS hardlinks
              → update_gitignore_for_shadows(path, ext_map)
              → if run_sync and created > 0: _run_capture(["sync"], path)
              → self.after(0, self.refresh)

generate_shadow_links key formats:
  ".zsc" → extension match  (Blood.zsc → Blood.zsc.cpp)
  "DECORATE" → exact filename, case-insensitive  (DECORATE → DECORATE.cpp)

update_gitignore_for_shadows pattern format:
  extension key → glob  (*.zsc.cpp)
  name key      → exact (DECORATE.cpp)   — no leading wildcard
```

### Nuitka build template flow
```
_scaffold_nuitka_build(path)
  → reads TEMPLATE_DIR/nuitka-build.ps1.template
  → replaces [PROJECT_NAME] with os.path.basename(path)
  → writes to path/build.ps1  (skips if already exists)
  → shutil.copy2 nuitka-build.bat.template → path/build.bat  (skips if already exists)
  → logs tips: "edit [ENTRY_SCRIPT] and [OUTPUT_NAME] before building"
  → returns list of actions taken (for retrofit summary messagebox)
```

---

## Main window layout

Header, then a vertical `tk.PanedWindow` holding the notebook (`stretch=always`,
minsize 200) above the OUTPUT pane (`stretch=never`), then the separator and
credit bar. The sash is coloured and carries a resize cursor because on the base
background it was invisible. Config: `output_pane_height` (int px) is the
user's preferred pane height — written only on a sash release while docked,
never by a clamp and never by the pop-out, whose geometry is session-only.
Every launch starts docked.

## Threading Model

tkinter is single-threaded: **all widget updates must happen on the main thread**.

| What runs in a worker thread | What the pump runs on the Tk thread |
|------------------------------|--------------------------------------|
| `subprocess.Popen` + stdout streaming | `_post(_do)` — writes to the log widget |
| File I/O (scaffold, retrofit) | `_post(self.refresh)` — rebuilds the treeview |
| `proc.wait()` | `_post(messagebox.*)` — dialogs |
| `_shell_capture(["git", ...])` | `_post(self._show_git_popup, name, content)` |
| a timer a worker wants set | `_post_after(delay_ms, fn, *args)` — posts the *timer setup* |

**Never call Toplevel(), widget.configure(), or any other tkinter API directly from a
background thread** — and that includes `after()` itself. `after()` from a worker is a
cross-thread Tk call: it usually works on Windows, raises "main thread is not in main
loop" when it does not, and on Linux simply BLOCKS with no error and no log line.

### The worker -> UI channel

`theme.UiPumpMixin` is the one sanctioned route. A worker hands a callable to `_post()`;
`_ui_pump()` drains the queue on the Tk thread every 50 ms. Windows mix it in beside a Tk
base class; controllers are not widgets and override `_ui_host()` to name the widget they
own. `tests/test_no_cross_thread_tk.py` enforces both halves — that workers post rather
than call, and that every subclass starts its pump.

**Start the pump before anything that can start a worker.** Until 2026-09-08 `App` started
its update poller fifteen lines ahead of `_start_ui_pump()`, so a poller that found an
update posted into a queue that did not exist and died with `AttributeError` on its own
thread — invisible under `pythonw`, and the message was simply lost. The pump needs a live
Tk and no widgets, so the earliest point in `__init__` is also the correct one, and
`tests/test_app.py::TestStartupOrdering` now asserts it rather than a comment claiming it.

`_post` is defensive as well as ordered: the queue is created on first use and
`_start_ui_pump` **adopts** an existing one rather than replacing it, so an early post is
delivered late instead of being discarded. It also logs an error, because a queue that
silently accepts an early post is how the ordering defect stays unfixed.

---

## Template System

`templates/` drives the scaffold/retrofit and build-pipeline features. All of it is copied
into `dist/templates/` by `build.ps1` -- **recursively**, because `gotchas/` is a
subdirectory and without `-Recurse` the shipped baseline would index files that are not
there -- and shipped to end users.

### `templates/app/`
App foundations for a new Python project: `app_paths.py`, `app_logging.py`, `conftest_starter.py`. Scaffolded once by the Scaffold dialog, never refreshed. `tests/test_app_template.py` runs them.

### `templates/drive/`
The live-driver starting point. **Lifecycle differs from its neighbours on purpose:** the baseline is compiled and synced, the gotchas are synced to the existing fleet, and this is only *scaffolded into new projects* -- it is a starting point people edit, so it is never judged outdated or overwritten. `tests/test_drive_template.py` keeps its `drive_ledger.py` and `window_capture.py` identical to the `src/helpers/` ones; `tests/test_drive_smoke_contract.py` holds its report to what the `frozen-smoke` release starter judges.

### `templates/sandbox/`
The Windows Sandbox GUI driver kit: host PowerShell + a guest agent drive a project's FROZEN build with real input, and pure Python judges the answers (fail closed). Measured in another project and imported as findings plus a working reference; `templates/sandbox/README.md` says what is kit, what is example, and how it relates to `templates/drive/` (complements, NOT combined: the in-process driver sees state and sends no input, the sandbox sends real input and sees UIA and pixels). Same lifecycle as `drive`: scaffolded once, never refreshed, never overwritten. Unlike `drive` it lands at the project root in the kit's own paths (`tools/sandbox_driver/`, `tests/`), because its tests locate it by them. `tests/test_sandbox_template.py` scaffolds into a scratch project and runs the kit's own tests there. Doctor (`helpers/sandbox_check`) reports BLOCKED only for a project that has the kit. The lesson is `templates/gotchas/sandboxed-gui-test-no-real-mouse.md`.

### `templates/claude-md-template.md`
No longer written into any project: Scaffold and Retrofit wire `CLAUDE.md` straight to
`project-baseline.md`. It stays because it is the reference an *untouched*
`BASIC_INSTRUCTIONS.md` is compared against (the Doctor's placeholder note, and
`instructions_migrate` deciding not to paste a template into `CLAUDE.md`). It contains an
`@include` pointing to `project-baseline.md` and placeholder sections for overview /
architecture / key files / rules.

### `templates/project-baseline.md`
A universal rules file `@include`d at the top of every retrofitted project's CLAUDE.md.
Updating this one file instantly propagates changes to all retrofitted projects without
touching individual CLAUDE.md files.

Contents: tokensave tool lookup table, **gotchas index**, documentation discipline table,
code quality rules, git discipline, and a "Compiling with Nuitka" section pointing Claude
at the build templates.

### `templates/nuitka-build.ps1.template`
Generic PowerShell build script for compiling any Python project to a standalone `.exe`.
Contains three user-facing placeholders (`[PROJECT_NAME]`, `[ENTRY_SCRIPT]`, `[OUTPUT_NAME]`).
`[PROJECT_NAME]` is auto-filled by `_scaffold_nuitka_build()` from the folder name;
the other two require manual editing before the first build.

Features: pre-flight checks (Python + Nuitka on PATH), `Clear-NuitkaOrphans` cleanup,
GUI defaults (`--onefile --enable-plugin=tk-inter --include-package=PIL,pystray`),
Anaconda bloat exclusions (`--nofollow-import-to=numpy/scipy/pandas/…`),
commented CLI variant block, conditional uncompressed payload sanity check.
`$ErrorActionPreference = "Continue"` wrapper around `2>&1` capture prevents
`NativeCommandError` from Nuitka's stderr progress lines (NUITKA_GOTCHAS.md #12).

### `templates/nuitka-build.py.template`
Python-based alternative to the PS1 template. Uses `subprocess.run()` (no stderr capture,
no `NativeCommandError` risk). Auto-detects project root via sentinel file walk.
Supports `--onefile`, `--clean`, and all Anaconda exclusions with documentation.
Inherently avoids all PowerShell-specific pitfalls.

### `templates/nuitka-build.bat.template`
One-line `.bat` launcher: `powershell -ExecutionPolicy Bypass -NoProfile -File build.ps1` + `pause`.
Bypasses execution policy so users can double-click to build without configuring PowerShell.

### `templates/gotchas/`

Cross-project failure modes, indexed by `project-baseline.md` and read on demand
rather than `@include`d. The distinction is the design:

* **`project-baseline.md` carries rules** — stable, short, loaded on every
  message in every project.
* **`gotchas/` carries knowledge** — accumulates forever, ~40 KB and growing,
  relevant to maybe one session in fifty.

`@include`-ing the corpus would cost that 40 KB on every message everywhere, and
worse, it would create pressure to *delete* entries to keep the file small —
exactly backwards for something whose value is that it accumulates. So the
baseline carries a four-row pointer table (cheap, always loaded) and the files
stay on disk (expensive, read when the table says to).

| File | Covers |
|---|---|
| `windows-filesystem.md` | Directory locks and the move-the-contents workaround, 8.3 paths breaking Nuitka binaries, venvs surviving a move while console shims do not, `os.walk` depth limiting, deriving system paths from the environment |
| `customtkinter.md` | Appearance mode at module scope, the second-`CTk()`-root flake, `after()` raising from a worker thread after teardown, one-row-per-item gridding, off-screen capture vs a hidden desktop |
| `shared-python-packages.md` | `sys.modules` aliasing vs re-export and the monkeypatch contract, PEP 420 across two distributions, Nuitka and editable installs, declaring a dependency in every install path |
| `agent-scripting.md` | Backslash escapes eaten between tool call and Python (silent tabs and BEL characters in paths), assert-before-write so a failed edit is a no-op, CRLF in multi-line searches, bulk renames rewriting the document that explains the rename |
| `agent-tool-contract.md` | Calling a project's own code as a tool, or giving it a CLI an agent can run: the `.agent-tool.json` pointer, "no surface yet" rather than a guess, and ten failures that raised nothing (a returned value read as a pass, silently ignored parameters, non-deterministic defaults, computed-not-verified, undeclared side effects, one envelope under a deadline). The specification stays in `docs/AGENT_TOOL_CONTRACT.md` |

**Admission criteria**, stated in the baseline so the corpus does not rot into a
junk drawer: a gotcha earns a place when it (a) cost more than ~15 minutes,
(b) failed **silently or misleadingly**, and (c) is not specific to one project.
Format is Symptom -> Cause -> Fix, with the measurement where one exists.

Criterion (b) is the load-bearing one. A failure with a good traceback teaches
itself; the entries worth keeping are the ones where the application kept
running and looked fine. Every entry in the initial three files came from a
real incident, most of them from a single extraction that pulled ~2,300 lines
out of PolyShield into PolyBedrock.

**`build.ps1` copies `templates/` with `-Recurse`.** Without it this
subdirectory does not ship, and the shipped `project-baseline.md` indexes three
files that are not in `dist\` — a broken reference in every project the manager
scaffolds thereafter.

### `templates/NUITKA_GOTCHAS.md`
Reference doc covering 14 known Nuitka pitfalls with cause + fix:
silent crash without `tk-inter` plugin, UTF-8 BOM in JSON config, cp1252 subprocess decode
crash, onefile path resolution via `NUITKA_ONEFILE_PARENT`, PowerShell Unicode parse errors,
`utf8NoBOM` PS5.1 incompatibility, VC++ runtime warning, `__selfdelete__` orphan files,
global Nuitka cache poisoning, exe size sanity thresholds (uncompressed not compressed),
`NativeCommandError` from Nuitka stderr with `$ErrorActionPreference = "Stop"`,
pywebview `--include-package=webview` conflict, and Anaconda base-env bloat.

---

## `src/tokensave-wrapper.py` — Claude Desktop Wrapper

Auto-detection script used as the MCP server command in `claude_desktop_config.json`.
Runs at Claude Desktop startup. Written to avoid console windows (`pythonw.exe`).
Reads `TOKENSAVE` and `SEARCH_ROOTS` from `manager-config.json` (same config as the manager).

```
Logic:
1. Load manager-config.json (relative to src/ → ../manager-config.json)
2. Check DESKTOP_PROJECT_FILE — use that path if it exists and has a valid DB
3. Otherwise: walk SEARCH_ROOTS, collect all .tokensave/tokensave.db paths
4. Pick the one with the most recent mtime (= last synced project)
5. Spawn: tokensave.exe serve -p <chosen-path>
   with CREATE_NO_WINDOW flag and EXPLICIT stdio handle pass-through
6. sys.exit(proc.wait()) — becomes the MCP server process
```

**Critical:** the `.tokensave` dir check must happen **before** `dirnames[:] = [d for d in dirnames if not d.startswith(".")]`
prunes it from the walk. This is a known footgun — the check is `has_ts = ".tokensave" in dirnames` before the prune line.

**ALSO CRITICAL ([Unreleased] fix):** the `subprocess.Popen` call MUST pass `stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr` explicitly:

```python
proc = subprocess.Popen(args,
    stdin=sys.stdin,
    stdout=sys.stdout,
    stderr=sys.stderr,
    creationflags=CREATE_NO_WINDOW)
```

Without those explicit args, Python's default "inherit standard handles" behaviour does NOT reliably propagate piped stdio handles to a console child process when the parent is `pythonw.exe`. The tokensave child gets unusable standard handles, never sees MCP messages from Claude Desktop, and Desktop times out at 30 s with `MCP server tokensave connection timed out after 30000ms`. Diagnosed in [Unreleased] by running the wrapper directly with `subprocess.PIPE` stdio and feeding a real MCP `initialize` request — default-inheritance Popen produced zero bytes from tokensave, explicit pass-through returned a valid response in <100 ms. **The wrapper script must stay single-threaded** — adding `import threading` and daemon threads introduces additional subtle stdio-handling issues under pythonw.exe. Live in-session pin reloading is deferred and must be implemented out-of-process. See `docs/MCP_INTEGRATION_GOTCHAS.md` for the full forensic write-up.

---

## System Tray

Uses `pystray` + `Pillow`. The tray icon is generated at runtime (64×64 dark circle with blue star).
Closing the window (`WM_DELETE_WINDOW`) and minimizing both call `withdraw()` — the process stays alive.
Quit is only available from the tray right-click menu.
Single-instance lock via Windows named mutex (`CreateMutexW`) prevents duplicate manager windows.

---

## VS Code extension lifecycle

The Manager ships an extension from `vscode-extension/`, and for a while the
copy installed in the developer's editor was three minor versions behind the
repository — `tokensave.tokensave-manager@2.3.0` against an `APP_VERSION` of
`2.6.0`. The pipeline that would have caught it already existed, in
`.github/workflows/release-extension.yml`, and existed *only* there: on a
developer machine the sole route to a `.vsix` was hand-running `vsce`.

### One pipeline, three callers

`build-extension.ps1` is that workflow, runnable locally, step for step:

```
npm ci  ->  rm out/  ->  npm run compile  ->  npm test
        ->  clear stale .vsix  ->  npm run package
        ->  python .github/scripts/verify_vsix.py  ->  [-Install]
```

The release workflow runs the same commands, and `ExtensionManagerDialog`
shells out to the script rather than reimplementing it. A GUI with its own copy
of the steps would drift from the release path, which is the failure this
closes.

Three details are load-bearing:

* **`npm ci`, never `npm install`.** A lockfile that disagrees with
  `package.json` must fail loudly; that disagreement is the bug.
* **`out/` is deleted before `tsc`.** TypeScript does not remove the `.js` of a
  deleted `.ts`, and `.vscodeignore` keeps `out/**/*.js`, so a stale module
  would ship indefinitely.
* **`vsce` is a pinned devDependency.** The workflow used to run
  `npx --yes @vscode/vsce`, which fetched whatever was latest that day — the
  one unpinned link in a pipeline whose whole point is `npm ci`.

Verification failure is a build failure. The verifier's exit code becomes the
script's, the batch launcher captures `%ERRORLEVEL%` *before* `pause` (which
always succeeds, and so used to mask every failure), and the dialog reports a
failed verification differently from a failed compile — "the artefact is not
trusted" is not the same diagnosis as "it did not build".

### Four signals, deliberately not merged

`helpers/vscode_extension.py` is Tk-free and testable, and answers:

| Signal | Read from |
|---|---|
| Source version | `vscode-extension/package.json` |
| Built version | the manifest **inside** the `.vsix` |
| Installed version | `code --list-extensions --show-versions` |
| Freshness | newest build input vs the artefact's mtime |

**Built comes from inside the archive, never the filename.** A filename is
metadata anybody can rewrite; the manifest is what VS Code installs the thing
as. Artefact discovery opens every candidate and keeps only those whose
`publisher`/`name` match — `max(mtime)` over the glob would be fooled both by a
`.vsix` copied in from elsewhere and by a renamed stale build.

**Freshness is a separate question from version parity**, and it is the only one
that can catch a project whose version never moves. PyScope's extension was
stale for weeks with all three of its versions reading `0.1.0`. So
`derive_status` reports `BUILT_DIFFERS` and `SOURCE_NEWER` as different states,
and checks the version first: bumping a version edits `package.json`, which is
itself a freshness input, so testing freshness first would report `SOURCE_NEWER`
for every bump and make `BUILT_DIFFERS` unreachable.

When the editor cannot be asked at all, the state is `UNKNOWN` rather than
`NOT_INSTALLED` — turning an absence of evidence into evidence of absence is
the same class of quiet untruth the whole feature exists to prevent.

### Spawning the editor

`code` on Windows is `code.CMD`, and `CreateProcess` only ever appends `.exe`
to a bare name — it does not consult `PATHEXT`. So `Popen(["code", ...])`
raises `FileNotFoundError` while the identical word works in PowerShell.
`helpers/vscode_tasks.resolve_editor_argv` resolves argv[0] through
`shutil.which` and is the single place that knows this; `open_in_editor` had
the bug and now shares the fix. Extension-listing calls drop any configured
flags (`--wait` would hang forever on an editor nobody can see); `open_in_editor`
keeps them, because opening a window is what they are for.
