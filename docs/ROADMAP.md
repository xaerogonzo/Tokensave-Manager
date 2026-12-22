# TokenSave Manager — Roadmap

This document tracks planned features and architectural direction. Items here are **proposals**, not commitments — each ships only after its design proves itself in earlier stages.

Status legend:
- ✅ Done — landed in a release
- 🟡 In progress — actively being built
- 🔮 Planned — design locked, not started
- 💭 Considering — not yet committed
- 🧊 Parked — deliberately not being done, with the reasoning recorded so
  it is not re-proposed. Not the same as blocked.

> **Where the recent history lives.** The per-roadmap sections below stop at
> Roadmap 8. Roadmaps 9 onward are recorded in
> [CHANGELOG.md](../CHANGELOG.md), which carries the narrative detail; the
> deferred-item registry is `memory/roadmap_backlog.md`. Roadmap 12 (VS Code
> integration) shipped 2026-08-26; Roadmap 15 (tokensave 7.11 integration and
> the extension's live test suite) is the most recent.
>
> The range is deliberately open-ended rather than a number that has to be
> edited on every roadmap — it said "9 through 12" for three roadmaps after
> that stopped being true.

---

## Agent tool contract — phase 1 shipped

- ✅ `docs/AGENT_TOOL_CONTRACT.md`: CLI as the canonical agent-facing seam, target-scoped vs self-scoped tools, side-effect classes, discovery pointer.
- ✅ **Manifest argument schema + tool identity** in `commands --json`: `tool` and `invocation` keys, derived from the parser (`cli_support.describe_cli`), additive only.
- 🔮 **Fleet delivery** of the contract doc, a short baseline pointer and optional `.agent-tool.json`, through the existing baseline/lessons path. Starts with a read-only audit of which projects have a headless CLI.
- 🔮 **A CLI template** for projects that only have a GUI drive; offered per project, never bulk-written.
- 💭 **`--plan` / `--apply`** for the mutating commands (`sync`, `commit-request`, `request`). None has a preview mode today.
- 💭 **MCP adapter generated from the manifest**, delegating to the CLI. Check Claude Code's current stdio-MCP and Skills behaviour first.
- 🧊 **A project-local `.claude/skills/` skill.** `.claude/` is gitignored, so it would never travel with the repo; the delivered-doc channel is the right one.

## tokensave 7.12 integration — shipped

- ✅ Integration check reports binary / servers / graph provenance / rules
  artifact as four facts, with its audit scope and limits.
- ✅ Claude rules drift check + `--fix-rules=<sha>` (local artifact only).
- ✅ Doctor index freshness from recorded provenance, not `last_indexed_version`.
- ✅ `discover` measured-turn count (#523); picker `--git-hook global` (#506).

### Follow-ups

- ✅ **Report the release notes of every version upgraded THROUGH.** The
  integration check's Upgrade span lists the releases in `(from, to]`, skipped
  ones included, from a recorded version transition (`helpers/tokensave_versions.py`).
- 🔮 **A "since last audited" baseline.** Only the latest transition is kept, so
  two upgrades before an audit (7.13.0 → 7.14.0 → 7.14.1) report `from` as
  7.14.0. Fixing it needs an acknowledgement step (the audit being run), which
  is why it was left out.
- 💭 **`_save_config` is not atomic** (`open(..., "w")` truncates first). Found
  while placing the version observation; a crash mid-save loses the config.
- 🔮 **A surface for `tokensave audit-edges`.** Comparative by design (index two
  commits, diff); a natural Doctor companion to graph trust.
- 🔮 **File the two drafts** in `docs/upstream-issues/` (resync skips the Claude
  rules file; no index provenance) once reviewed.
- 💭 **The RETURNED user-scope entry.** `~/.claude.json` carries a tokensave
  entry while `mcp_user_scope_retired` is true; the MCP Integration dialog is
  where that belongs.

## MCP posture — shipped

### ✅ One rule, one screen, two honest tiers. Details in CHANGELOG.md.

The MCP surface had five panels each correct about its own question and
nothing that composed them, so a machine with working multi-project
isolation read as fifteen mandatory steps. `helpers/mcp_posture.py` splits
`tier` (what a project's own config declares) from `service` (how it is
actually served), and the overview panel answers the question a user
actually has.

The measurement that drove it: four tokensave servers running, one per
project, and one of them serving a project with **no `.mcp.json` at all**.
Per-project binding is a determinism upgrade, not a prerequisite.

### 🔮 Doctor reports posture

`read_posture` is a pure aggregate over readers Doctor already calls, so a
Doctor rule is a few lines. Deliberately not shipped with the dialog: the
Doctor has been fixed once for nagging, and a rule that fires on every
`AUTOMATIC` project would repeat that. The rule worth having is narrower —
`SERVICE_UNSERVED` and `SERVICE_WRONG` only, which are the two states that
are actually wrong.

### 🧊 A wizard that applies the whole plan in one click

`plan_independence` could drive one. It deliberately does not. Every step
routes to a writer that owns its own confirmation, backup and gate — and
the Desktop retirement's gate re-asks whether Desktop is running
*immediately* before writing, because a gate answered a minute ago is not a
gate. Collapsing those into a single button would trade the reviewability
this whole change exists to restore for one fewer click.

---

## Multi-agent support (Cursor) — shipped

### ✅ Cursor as a peer of Claude Code. Details in CHANGELOG.md.

Four surfaces: the agent-CLI registry (`helpers/agent_cli.py`), project-scoped
`.cursor/mcp.json`, inlined rules files (`AGENTS.md` + `.cursor/rules/*.mdc`),
and Cursor CLI chats in the Tasks tab.

**Live-verified 2026-10-31 and 2026-11-01** against the real Cursor CLI and IDE: the
CLI flags, stdin prompts, global and project MCP, and which hooks fire headlessly.
`docs/AGENT_BACKENDS.md` "Verification status" lists what was measured and what is
still only fixture-checked.

### ✅ Cursor setup check and repair (Settings -> AI)

`helpers/cursor_hooks_repair.py` quotes the tokensave hooks `tokensave install`
writes unquoted (it re-writes them on every upgrade), after a diff, a backup and a
run of each command, and restores the file if one fails. `helpers/memory_snapshot.py`
gained a survey so **Refresh snapshots…** can re-take stale Claude-memory copies. The
check reports both, and a log-only startup check (at launch and after a tokensave
upgrade) says when the hooks are broken. Not built: editing Claude's own hooks, and
running the repair by itself after a tokensave upgrade.

### ✅ Claude <-> Cursor handoff (Tasks tab, right-click)

Cursor's own Claude importer did not run on the machine this was built on, and is not something the Manager can switch on. `helpers/agent_handoff.py` builds a bounded brief from a Claude transcript and opens Cursor's agent on it. Live-verified: Cursor read the git-ignored brief and reported its branch, change count and opening words correctly. Cursor -> Claude is built too, from Cursor's own transcripts (`~/.cursor/projects/<project>/agent-transcripts/<id>/<id>.jsonl`, captured not assumed). Not built: carrying either agent's memory, and the shared ledger in Phase 3.

### 🚧 Shared handoff ledger (Phase 3) - first slice shipped

Built: `helpers/handoff_ledger.py` and `manager-cli handoff --action publish|list|status|clear`, opt-in via `enable_agent_handoff`. Built and installed on the author's machine (2026-10-31, with the person's approval of the exact diff): the Cursor `sessionEnd` hook (`helpers/cursor_hooks.py`) and `handoff --action marker`. Settings -> AI has the switch and the Projects tab has "Enable agent handoff here…". `session_context.gather` is multi-source: a Cursor session's prompts are no longer hidden behind a Claude note. Decisions are mirrored into tokensave memory (`helpers/handoff_memory.py`, after every publish and on `handoff --action mirror`): the ledger stays authoritative, the memory is a derived index that is re-checked rather than remembered, and a mirror that cannot run is a `pending` warning on a publish that still succeeded. Doctor reports an unreadable or un-ignored ledger (`audit_handoff_ledger`). Phase 3 is complete. Settings -> AI has presets ("Claude only", "Claude and Cursor") and a free "Check Claude/Cursor setup", and Doctor reports the same findings when anything is not passing. A paid "verify live" probe (re-running the flag measurements after an agent upgrade) and a button for the Cursor hook are not built. **Phase 4, stage A (delegated execution) is built** (`docs/ORCHESTRATION.md`, `helpers/orchestration_*.py`, the Tasks tab's "Agent tasks" view, off by default behind `enable_agent_orchestration`): hand a task to Claude or Cursor, it works in its own worktree and branch, git measures what changed, you accept (records only; merges nothing), reject, or discard the copy. Run live against both real agents on a scratch repo: result ready, session id and agent-reported usage recorded, the project checkout untouched. Not built: stage B (cross-agent review) and stage C (event-driven), a CLI or agent-initiated launch (decision D4), shell-capable runs, and a "merge this branch" button (decision D2: merging stays in the Git tab). How an agent is told the command exists: a git-ignored `CLAUDE.local.md` block (`manager-cli handoff --action rule`), written by `helpers/handoff_rules.py`. The ledger lives under the git common dir, so every worktree of a clone shares it and no ignore rule is needed; a plain folder falls back to `.tokensave/`.

### 🔮 Third agent (Codex CLI / Gemini CLI / opencode)

The registry exists so this is a table row. `AGENTS.md` already serves all three,
and all three are already listed in the tokensave MCP picker. What each needs
measuring for is its own capability row: print flag, whether it takes the prompt
on stdin, and whether it has a system-prompt flag.

### 🧊 Cursor IDE session history (`state.vscdb`)

Deliberately out of scope. The Tasks tab reads the **CLI** chat store
(`~/.cursor/chats/*/meta.json`), which is small JSON beside the transcript. The
IDE keeps its own history in a SQLite `state.vscdb` that a running Cursor holds
open, and reading it would mean a lock risk plus a second reverse-engineered
schema for a surface the Manager does not otherwise touch. Revisit only if
Cursor documents it.

---

## Instruction delivery — Phase 1 shipped

The Savings panel's Opportunity number (858 `Read` + 54 `Grep` turns that a
tokensave query could have served) had a cause nothing could see: the shared
baseline was reaching **5 of 18 projects**. Claude Code reads `CLAUDE.md`, and
Retrofit had been writing the rules into a `BASIC_INSTRUCTIONS.md` that nothing
linked — including in the three projects carrying the most session time.

- ✅ `helpers/instructions_posture.py` — carriage vs reach, three-valued,
  derived at render time, bounded include walk with ancestry-based cycle
  detection. Identity comparison, not filename matching.
- ✅ `helpers/instructions_wiring.py` — the one writer. Repairs a single
  topology, never deletes, preserves line endings and authored prose.
- ✅ Retrofit consumes the classifier instead of its own substring test.
- ✅ `InstructionsDialog` — fleet view, per-row and bulk wiring (plan →
  confirm → re-read → write → re-read), agent-rule generation kept separate.
- ✅ Doctor rule that keeps `UNKNOWN` unknown.

### Follow-ups

- 🔮 **Phase 1 remainder: the oversized-chain split offer.** Rows over the
  200 KB review threshold (OpenChem ~893 KB, Fortuna ~358 KB, LexForge ~273 KB)
  should offer to move the append-only lesson log into a `docs/` file that is
  NOT included, leaving a heading index. Per project, never bulk, and the
  proposal must show the COMPLETE transformation before a byte is written.
  Measured and reported today; not yet offered as an action.
- ✅ **Phase 1 remainder: the oversized-chain split offer.** Shipped as
  `helpers/instructions_split.py`. LexForge applied: 283,874 -> 20,186 B of
  resolved chain (-93%), 118 of 119 sections moved to `docs/LESSONS.md`,
  reachability unchanged. OpenChem (960 KB -> 31,702 B) and Fortuna
  (363 KB -> 21,187 B) are computed and HELD while their sessions are live.
  The boundary is proposed from a byte budget and moved by a person: no
  mechanical discriminator survives the fleet, and on LexForge the budget
  landed mid-log.

  **The module's "the tail is the log" premise was falsified by two of the
  three projects it was written for** — Fortuna's log is section [2] of 5 and
  OpenChem's LAST section is a 64 KB operational standard — so the model takes
  an explicit `move_indices` set and renders the index where the moved run was.
  All three applied: fleet always-loaded **1,924,101 -> 469,572 B (-75.6%)**,
  reachability unchanged.

  Shipped since: `dialogs/instructions_split.py` puts the offer on the row it
  applies to. Per project, never bulk — every section is listed with its byte
  cost and a tick, and nothing is ticked on open, because the budget's tail
  guess was wrong on three of the four real files it met. Three guards are
  mutation-tested: building the proposal writes nothing, applying writes
  exactly the two files it represented, and re-introducing the pre-tick fails.

  Shipped since: **`##` is no longer the unit.** Sections are a two-level tree
  and a `###` moves on its own, which takes OpenChem's kept "Verification
  standard" from 64,030 B to 567 B of actual convention — the file goes
  83,323 -> 19,865 B, a further -76%. A second split now MERGES into the index
  the first one wrote instead of writing a rival block beside it, appends to
  the existing target under its own digest guard, and files an orphaned `###`
  under a `## From:` heading rather than whatever unrelated section precedes it.

  Fortuna is the honest exception and stays as it is: its whole 339 KB log is
  ONE `##` with no headings at all. Its entries ARE reliably marked — 547
  paragraph-initial bold lead-ins against 34 wrap artifacts, and the same ratio
  holds on the other two projects — but listing them costs **32,840 B**, more
  than Fortuna now keeps loaded in total. So the index records the count and
  how to grep for them. Giving that log real `###` headings is an editorial
  job for its owner, not something this tool should guess at.

  Shipped since: **the split reports what it is about to strand.** Applying it
  to three projects produced three different silent failures on one day — a
  guard's hand-kept covered list, a whole-file exemption, and stale prose
  citations in committed source (21 files in one project, 13 in another, 61 in
  a third). None raised anything, because the file still existed. The dialog now
  states the population on open and never blocks on it. Recorded as rule D1e and
  as `gotchas/moving-content-moves-its-guards.md`; the baseline ratchet was
  raised 7,000 -> 7,500 B deliberately to carry the index row.

  Shipped since: **install identity and fleet ownership.** The Manager records
  where it ran and asks two questions rather than one — *where am I* and *who
  owns the fleet* — because they stop being the same question once a second
  installation exists, which is a live condition here. One dialog, one button,
  reusing the existing writers; it refuses bulk repair for a split or partial
  fleet, and shows both baselines with content hashes rather than inventing a
  version order. Runbook in `docs/RELOCATING.md` and a Help topic.

  Remaining: none — both closed 2026-09-11, and both had gone stale in place.
  - **OpenChem's residual** was resolved by the `###` granularity recorded 30
    lines above: the kept "Verification standard" is 567 B of convention, not
    64,030. This block still called it open, which is the hazard of recording
    a follow-up and its resolution in two places.
  - **`docs/LESSONS.md` is tracked.** Measured: LexForge has it committed with
    its citations repointed (`311e7b7`) and a clean tree. Fortuna and OpenChem
    were prompted; committing stays each owner's call.

- ✅ **The tokensave rule named tools, so the shell walked past it** (PR #46).
  A session paged its own `docs/LESSONS.md` with `sed -n`, which is not `Read`,
  `Grep` or `Glob` and so was covered by no sentence in the rule. The rule now
  names the **act**; `literal` vs regex is the discriminator for a search, not
  grep vs tokensave; and the 912-turn figure is recorded as a **floor** because
  it counted no shell reads.

- ✅ **The anti-monolith caps went from 192 violations to zero** (PRs #50,
  #52, #53, #54). Recalibrated two caps that were not gates (complexity 10
  surfaced 150 across **86 of 202 files** -- at that spread the cap is the
  outlier, not the code; method length 100 surfaced 38), then cleared every
  remaining violation: both oversized modules split, both oversized classes
  under 40, all 17 complexity and all 6 method-length violations gone.
  `file_lines` 1500 and `class_methods` 40 were measured and left alone --
  two violations each is what a working cap looks like.

  Rule A's canonical-tool line was wrong and is fixed: it named
  `tokensave_complexity` while freezing semantics tokensave does not
  implement. They are different measurements (28 vs 21 on `compute_split`),
  and the gate runs `helpers/doctor_rules`.

- ✅ **Doc sweep 2: the map moved, the failure mode moved with it.** Within a
  day of becoming canonical, `ARCHITECTURE.md`'s Repository Layout was
  missing **14 modules** and stating three counts that were all wrong (96
  helpers against 108, 47 dialogs against 53, and a legacy summary still
  claiming 22 dialogs and 4 controllers). Fixed, and then guarded:
  `tests/test_architecture_doc.py` asserts every module is named and every
  stated count matches the filesystem. Correcting numbers by hand only
  resets a clock.

- ✅ **Doc sweep: the always-loaded file carried a 35%-complete copy of
  ARCHITECTURE.** `## Project Structure` named **66 of 187** modules for
  **16,722 B on every message**, while `docs/ARCHITECTURE.md` named 178 and is
  read on demand. Cut to a pointer plus the shape that does not drift; the one
  module documented only there (`dialogs/relocate.py`) and two in neither
  (`helpers/vscode_extension.py`, `dialogs/extension_manager.py`) were added to
  ARCHITECTURE first, and the wrapper's single-threaded **MUST** was moved into
  the surviving key-files table rather than deleted with its tree. Chain
  **85,303 -> 70,444 B (-17.4%)**.

- ✅ **Phase 1b: shrink the baseline, harvest the big three.** Done as a
  separate commit series so Phase 1's wiring measurement stayed clean. The
  Nuitka and Tkinter sections moved into `templates/gotchas/`; the tokensave
  section became a rule with a trigger. **8,192 B -> 6,260 B (-24%)**, which
  across the 15 projects that resolve it is ~28,980 B no longer loaded per
  pass. Reachability re-measured afterwards and **unchanged** — content moved,
  plumbing did not. Harvest: 633 headings triaged, 92 clustered, 3 new gotcha
  files plus 4 entries on `agent-scripting.md`. (Byte figures corrected in
  Phase 3: the pair first reported here, 8,273 -> 6,348, reproduces under no
  line-ending convention and came from an intermediate state.)

- ✅ **Phase 3: full-fleet gotcha harvest.** Run BEFORE Phase 2 — content-only,
  no new contract, so it does not belong inside an architecture commit series
  (rule F). **The ~1.6 MB estimate recorded here was ten times too high**: that
  figure was the big three, already harvested in 1b. Re-measured, the remaining
  corpus was **162,572 B / 125 headings / 11 projects**. Mined heading-first,
  then lead-lines-only from the opaque containers, and only then were approved
  section bodies read. Four new files — `powershell-silent-failures.md`,
  `empty-is-not-unknown.md`, `windows-subprocess.md`,
  `elevation-and-privilege.md` — plus three sections on
  `shared-python-packages.md`. Library **48,676 -> 77,141 B, 13 files**, still
  never `@include`d; baseline **6,260 -> 6,623 B** for four index rows, against
  a 7,000 B ratchet. Reachability re-measured and unchanged again.
  Two clusters were **rejected on the ≥2-repository gate** — a CustomTkinter
  `after`/`configure` trap and a body of ZScript modding rules — and the second
  disproves the plan's own prediction that game-mod pipelines were the missing
  domain.

- ✅ **Phase 3, second pass: harvest what Phase 2 cost.** The fleet pass mined
  other projects; this one mines the work just done, against the same bar. New
  `wiring-in-an-external-analyzer.md` (four unrelated upstreams: which stream
  carries findings, whose coordinate base, a severity field with no information
  in it, a cache written into the analysed project, and an npm package that is
  not the tool), plus three extensions that cost no index row. **Library
  77,141 -> 93,119 B, 14 files**; baseline 6,623 -> 6,724 B, 276 B under the
  ratchet. Reachability unchanged. The file records its own adapted admission
  criterion — ≥2 unrelated UPSTREAMS — because the ≥2-repositories test does
  not fit a fact about somebody else’s tool.

- ✅ **Phase 2: ingest editor diagnostics.** Shipped. The plan framed the split
  as "our rules vs their rules"; the real line is that a producer the Manager
  RUNS and PARSES emits `findings` while a verdict it RECEIVES already-rendered
  is an `observation` — which made the headless half (ruff / pyright /
  markdownlint, one capability table) need no new plumbing at all. New:
  `helpers/headless_analyzers.py`, `helpers/observations.py`,
  `vscode-extension/src/observations.ts`, `analyze` + `observations` CLI rows,
  three Run Checks rows, a Doctor rule and `report what=observations`.
  Measured along the way: ruff’s severity field says "error" for 1,812 rows out
  of 1,812; pyright is 0-based; markdownlint writes findings to stderr;
  `ruff check` writes `.ruff_cache/` unless `--no-cache` is passed, which is
  what keeps `analyze` PURE_READ. The editor half reports `analyzed_files` as
  UNKNOWN permanently, because `getDiagnostics()` cannot enumerate it.

- ✅ **Phase 2c: the analyzers are obtainable from the GUI.** Shipped.
  `helpers/install_analyzers.py` + a compact Analyzers section in the Tool
  Manager. Two package managers described by their verbs rather than a new
  download stack: npm for pyright and markdownlint, **uv for ruff** — because
  ruff is NOT on npm (the package of that name is an unrelated coroutine
  library) and a second GitHub-release downloader would have duplicated
  `install_tokensave`. A missing package manager is a state, not an error: the
  row shows the exact command and the button is disabled rather than doomed.
  The section is compact because the dialog had 84 measured pixels of slack.

## Roadmap 6

### ✅ Tasks tab — Claude Code session + worktree visibility. Shipped Roadmap-5 (2026-05-25). Details in CHANGELOG.md.

### ✅ Claude CLI commit message fix (`--append-system-prompt` removed). Shipped Roadmap-5 (2026-05-25). Details in CHANGELOG.md.

### ✅ Code-health audit + remediation (2026-05-25)
- Rebuilt tokensave index (eliminated Windows dual-path artifact)
- Extracted `TrayManager` from `App` (`src/helpers/tray_manager.py`)
- Reduced `_do_draft_changelog` CC 12 → ≤4 (`src/controllers/ai_tasks_ctrl.py`)
- Filed upstream tokensave bugs: path-normalization (#87), health details (#82), redundancy tool (#83), install path-with-spaces (#81)

### ✅ Commit-message scope heuristic fix (2026-05-25)
Multi-doc-file commits now use the dominant directory as scope (e.g. `docs(upstream-issues): update`) instead of listing filename stems. (`src/helpers/commit_messages.py`)

### ✅ `mcp_config._apply` CC reduction (2026-05-25)
Extracted `_log_to_app` + `_apply_running_guard` from `_apply`; CC dropped ~11 → ~4. (`src/dialogs/mcp_config.py`)

### ✅ Ask tab — final-message streaming (2026-05-25)
Agent loop now streams the final-turn tokens to the UI in real time via a buffered 50 ms flush loop (prevents Tkinter widget-toggle jitter). Tool-call turns use non-streaming as before. (`src/agent.py`, `src/controllers/ask_tab.py`)

### ✅ Ask tab overhaul (2026-05-25)
Separate `ask_tab_llm` config independent of commit-message model; Claude CLI provider path; project context injection on fresh conversations; auto-clear on project switch; session log persistence (`logs/ask_sessions.md`); tokensave CLI subcommand fix (`tokensave tool search` / `tokensave tool context` after upstream removal); help tab comprehensive static content rewrite. (`src/controllers/ask_tab.py`, `src/dialogs/settings.py`, `src/agent_tools.py`, `src/controllers/help_tab.py`)

### ✅ Gitignore AI Suggest (2026-05-25)
One-click AI-powered gitignore pattern recommendations in the `.gitignore` editor. CodeGraph SQLite (`.codegraph/codegraph.db`) used as zero-cost project file listing when available; falls back to `os.listdir`. Reuses `ask_tab_llm → commit_message_llm` config chain. Two redundancy checks (exact match + path-scoped basename match) prevent suggestions like `src/__pycache__/` when `__pycache__/` is already ignored. (`src/dialogs/gitignore.py`, `src/helpers/readme_patch.py`)

### ✅ Doc Update Automation — Tier A + B subset (2026-05-25)
**Tier A:** `📝 Documentation` snippet category in Reference tab with 7 curated copy-paste prompts (README feature bullet, CHANGELOG entry, architecture section, memory file entry, consistency check, migration note, PR from CHANGELOG). (`src/prompts.py`)

**Tier B subset:** New `📝 Doc Updates…` right-click dialog drafts CHANGELOG.md `[Unreleased]` bullets AND README.md "Recent highlights" sub-section content from a commit range. Per-tab thread isolation (`_tab_state[key]["stop"]`), WM_DELETE_WINDOW cancels ALL tabs, Apply routes through ProposalBridge for old-vs-new diff review. Mixed-commit edge case (commit touching both code AND docs) included with explicit boundary note. Sparse-commit safety net (avg subject length < 15 chars) appends changed-file paths to the prompt. README path uses append-only sub-section insertion (`insert_readme_highlights_subsection`) instead of full-block regeneration — preserves all existing sub-sections even with small local models. (`src/dialogs/doc_drafter.py`, `src/helpers/doc_drafter.py`, `src/helpers/readme_patch.py`, `src/controllers/projects_tab.py`)

**Deferred to Roadmap-7:** Architecture tab (`docs/*.md` picker + CLAUDE.md blueprint injection), Memory tab (frontmatter + path-encoding via `claude_tasks.py`), Tier C auto-suggest-after-commit banner.

---

## Roadmap 7

Theme: **Markdown Manager, Tokensave-Grounded Drafts, Audit Lifecycle.** Roadmap-6 hardened the doc-drafter for two files (CHANGELOG, README); Roadmap-7 generalizes it into a registry-driven Markdown Manager covering every doc type the project ships, grounds every draft in tokensave file:line context (so Ollama stops hallucinating symbol names and Claude CLI gets the same evidence Ollama does), and turns `docs/ROADMAP.md` from a write-only document into a managed lifecycle (audit → plan → ship).

Roadmap-7 shipped across an extended cascade plan (rounds v3 → v4.10, 2026-05-27). See `~/.claude/plans/write-a-comprehensive-plan-elegant-cascade.md` for the full round-by-round design and audit findings. Per-theme shipping notes below; cumulative entries in CHANGELOG.md `[Unreleased]`.

### ✅ Theme A — Markdown Manager via curated DocType registry. Shipped cascade v3-v4 (2026-05-26 → 27).
`helpers/doc_types.py` exports the `DocType` dataclass; registry seeded with `changelog`, `readme`, `architecture`, `roadmap`, `memory`, `docs_generic`, `tokensave_guide`. Each new patcher (`architecture_patch.py`, `roadmap_patch.py`, `memory_patch.py`, `generic_doc_patch.py`) mirrors the Phase 2.1 pure-`_compute_*` + IO-wrapper shape. DocDrafterDialog now spawns one tab per DocType with the file-picker UI for memory + docs_generic. (`src/helpers/doc_types.py`, `src/helpers/{architecture,roadmap,memory,generic_doc}_patch.py`, `src/helpers/doc_drafter.py`, `src/dialogs/doc_drafter.py`)

### ✅ Theme B — Tokensave + codegraph grounding. Shipped cascade v4-v4.2 (2026-05-27).
**B1 (universal grounding block)** lives in `helpers/doc_grounding.py` with named recipes (`commit_range_context`, `architecture_overview`, `roadmap_evidence`, `module_deep_dive`). v4.1 added a parallel codegraph grounding source (`build_codegraph_block`) including the `codegraph affected --stdin` path for test-impact mapping; `build_combined_grounding` merges both sources with per-source cap + line-level dedup (v4.4 dedup-first ordering fix). v4.2 extended grounding to commit-message draft, PR draft, AI Code Review, and the Ask tab (non-agentic path) with a Settings-level master toggle `enable_llm_grounding`. **B2 (Ollama agentic tools)** ships via the `🔍 Tokensave tools` per-tab checkbox. (`src/helpers/doc_grounding.py`, `src/helpers/codegraph_freshness.py` *(new v4.3)*, `src/helpers/commit_messages.py`, `src/helpers/pr_draft.py`, `src/dialogs/ai_code_review.py`, `src/controllers/ask_tab.py`)

### ✅ Theme C — Ollama quality knobs. Shipped cascade v3-v4 (2026-05-27).
`num_ctx` exposure in Settings; per-DocType `gen_params` via the `DocType` dataclass; `🔁 Regenerate with feedback` button surfaces the rejection reason on retry; few-shot examples injected only on Ollama path; warm-up ping eliminated cold-model jank. v4.3 added the elapsed-time "Drafting on Ollama (12s)…" tick and v4.4 added a self-enforced hard-timeout fallback (G6) when the OS-level subprocess hangs. (`src/helpers/llm.py`, `src/dialogs/settings.py`, `src/helpers/doc_drafter.py`, `src/dialogs/doc_drafter.py`, `src/helpers/doc_types.py`)

### ✅ Theme D — Backend documentation. Shipped Roadmap-7.
`docs/AGENT_BACKENDS.md` exists and documents the three backend tiers (Anthropic API, Claude CLI print-mode, Ollama LocalAgent) and the asymmetry that B1 grounding works for all but B2 agentic tool-use is Ollama-only. The Claude Agent SDK spike was time-boxed and deferred (no observed user-facing gap that the spike would close).

### ✅ Theme E — Codegraph freshness UX as the lightweight Audit substitute. Shipped cascade v4.3 (2026-05-27).
The original Theme E full Roadmap Manager dialog (Audit → Plan → Ship tabs) was deferred to Roadmap-8 in favour of a leaner shipped subset: `helpers/codegraph_freshness.py` provides `ensure_fresh` (blocking pre-grounding refresh), `kick_autosync` (two-layer debounced background sync on project select), and `maybe_prompt_reindex` (once-per-session "broken index" dialog). The Projects tab CodeGraph column gains health glyphs (✓ indexed / ⏳ stale / ⚠ under-indexed). `roadmap_parser.py` + `roadmap_patch.py` already exist and were dogfooded by the cascade plan rounds themselves. The full lifecycle dialog is captured as a Roadmap-8 backlog item.

### Order of work — completed
Implementation reordered as live testing on the doc-drafter surfaced regressions; the actual shipping sequence is preserved in the cascade plan's round-by-round structure. Highlights: prompt tone-down → three-signal candidate selector → multi-section + hallucination protection → grounding injection (Theme B1) → codegraph parity (B1 extension) → grounding everywhere (commit/PR/review/Ask) → codegraph freshness UX → privacy feature. Final markdown sweep wraps Roadmap-7.

### Cross-cutting invariants (held throughout)
- ProposalBridge gates every Apply path; no direct file writes.
- New patchers mirror the Phase 2.1 contract: pure `_compute_*` helper + IO wrapper; compute output byte-identical to write-then-read.
- All existing Phase 1.5–2.1 doc-drafter unit tests pass after every theme lands (registry migration is behavior-preserving for `changelog`/`readme`).
- `python -m compileall src/ -q && python -m pyflakes src/` exits 0 after every round.

### Deferred to Roadmap-8
See `memory/roadmap_backlog.md` for the authoritative deferred-items registry. Headline items: full Roadmap Manager dialog (Theme E), multi-remote push (GitLab + Codeberg + per-push remote selection), Claude Agent SDK migration spike, novice-gotcha UI polish (`memory/novice_gotchas_ai.md`), full-UX audit across all tabs, full doc-drafter quality model (weighted truncation, LocalAgent scratchpad cap, `BackendCapabilities` dataclass), `mcp_config._render_block` CC reduction, unified sub-section parser, hidden subsection-ID anchors.

---

## Roadmap 7.5

Theme: **PR Pipeline hardening + automated bug-finding pipeline.** Evolved Draft PR and Test Manager into a lightweight end-to-end workflow: branch diff → changed files without tests → AI-generated test stubs → tests go green. Shipped on branch `Roadmap-7.5-Audit` (PR #9 → Roadmap-7.5, 2026-05-27).

### ✅ PR base branch override. Shipped v4.14 (2026-05-27).
Per-project config key `raw["pr_base_branch_override"][path]` lets you target any branch (e.g. `Roadmap-7.5` instead of `master`) without changing git tracking config. `_resolve_pr_base` wraps all three PR paths. Right-click the Draft PR button → `"Set PR base branch…"` to set or clear. (`src/controllers/git_tab.py`, `src/helpers/pr_draft.py`)

### ✅ Diff strategy fixed. Shipped v4.14 (2026-05-27).
`generate_pr_draft` used to diff HEAD vs working tree (`_pending_diff`). Now uses `_branch_diff` — `git diff <merge-base>` (no trailing ref) — so committed + staged + unstaged changes all inform the PR body. Preserves pre-commit drafting: users can draft a PR before their final commit and still get the full diff context. (`src/helpers/pr_draft.py`)

### ✅ Test gap detection module. Shipped v4.14 (2026-05-27).
`suggest_tests_for_diff(project_root, git_exe, base)` in new `src/helpers/test_gap_report.py`. Runs `git diff --name-only base...HEAD`, cross-references `scan_coverage_gaps`, auto-detects scaffold template per file. Returns only changed files with no tests — not the whole coverage-gap list — so the signal is focused on *this PR*.

### ✅ `🧪 Test Gaps…` standalone Git tab button. Shipped v4.14 (2026-05-27).
Resolves the base branch, opens a dialog with the full gap panel (checkboxes, Generate stubs, AI generate, Cancel). Works without touching the PR draft dialog — essential for users who draft PRs via the Claude CLI path (which spawns an external terminal and doesn't show a dialog).

### ✅ AI test generation in Scaffold tab. Shipped v4.14 (2026-05-27).
New `src/helpers/test_gen_llm.py` — `generate_ai_test_content` with auto/claude_cli/llm dispatch. Backend radio row in the Scaffold tab (not Settings). `✨ AI Generate…` button generates real assertions; `📝 Generate Test File` writes them. Yellow discard-protection banner guards against accidentally wiping a loaded AI draft when changing the source/template selector. (`src/dialogs/test_manager.py`, `src/helpers/test_gen_llm.py`)

### ✅ UX clarity fix. Shipped v4.14 (2026-05-27).
Renamed `"Use API key (inline dialog)"` → `"Use Ollama / API (inline dialog)"`. The path was always provider-agnostic (Ollama, Anthropic, OpenAI-compat) but the label was steering users away from it.

### ✅ Code-health audit (Roadmap-7.5-Audit branch). Shipped v4.14 (2026-05-27).
Dead code removal and CC reduction across `doc_drafter.py`, `settings.py`, `commit_messages.py`, `scrub_history.py`, `git_scrub.py`. All changes verified with `python -m pyflakes src/` (zero warnings) and `pytest tests/ -m "not tk"` (301/301 pass). Full details in CHANGELOG.md v4.14 Fixed section.

### The recommended workflow (post Roadmap-7.5)
1. Make changes on a feature/audit branch.
2. Click **🧪 Test Gaps…** on the Git tab → see only the changed files that need tests.
3. Check the files you want covered → **📝 Generate stubs** (instant template) or **✨ AI Generate** (Ollama writes real assertions).
4. **Run All** in Test Manager → confirm green.
5. **Draft PR** → CLI path (uses Claude subscription, external terminal) OR right-click → **Use Ollama / API** (local, free, shows test-gap panel inline in the dialog).
6. The PR body is generated from `git diff <merge-base>` → includes your uncommitted work if you haven't committed yet.

---

## Roadmap 8

**Direction**: Roadmap-7 made every doc-drafting / AI-assist surface
grounded and reliable, then v4.12 + v4.13 locked in a regression-proof
test gate and a novice-friendly Test Manager. Roadmap-8 is about
**closing the loop between local work and the GitHub experience**: PR
checklist polish, CI status surfacing, the long-deferred Roadmap
Manager dialog, and the broader UX audit that turns the manager from
"works for power users" into "works for a complete novice".

The headline ~45 items are organised into eight themes (A–H) with three
priority tiers. **Pick 2-3 themes from the 🎯 Recommended tier for the
actual Roadmap-8 round.** The 💡 Stretch and 🌙 Long-tail tiers are
candidates for Roadmap-9+ or fill-in-between rounds. The authoritative
per-item registry remains `memory/roadmap_backlog.md`.

---

### 🎯 Recommended for Roadmap-8 (pick 2-3)

#### Theme A — Test Manager polish + v4.13 follow-ups
The Test Manager shipped in v4.13 but six specific gaps surfaced in the
ship session. All are small, all reinforce the "novice-friendly" goal.

- ✅ **Step-0 sum-bug fix**: Sync PR Checklist over-counts when "Run
  All" duplicated totals across every row (e.g. 5648/5648 instead of
  353/353). A cache-level `summary` block now wins; per-file summing is
  the legacy/single-file path. Shipped 2026-07-28. (`src/dialogs/test_manager.py`)
- 🔮 **CI status indicator inside the manager**: poll `gh run list
  --branch master --limit 1 --json conclusion` and render a 🟢/🔴/🟡
  badge in the Test Manager status bar so users don't have to alt-tab
  to GitHub. See backlog `[v4.13 chat]`.
- 🔮 **"Refresh PR body from Draft" button**: companion to Sync
  Checklist; rewrites the WHOLE body via `gh pr edit --body-file`
  with a confirm-diff step.
- 🔮 **Auto-fill merge commit body from CHANGELOG `[Unreleased]`**:
  `gh pr merge --subject ... --body ...` populated by the manager
  instead of GitHub's default title-only body.
- 🔮 **"Manager source changed — restart required" hint**: background
  mtime check on `src/*.py` against startup snapshot; non-modal banner
  on detect so users don't get stuck on stale module state (the v4.13
  ship session footgun).
- 🔮 **pytest-cov line-level coverage for Tab 2**: replace filename
  heuristic with real coverage data so "✓ tested" actually means tested.
**Critical files:** `src/helpers/test_discovery.py`, `src/helpers/pr_checklist.py`,
`src/dialogs/test_manager.py`, `src/helpers/pr_draft.py`.

#### Theme B — Roadmap Manager full lifecycle dialog (Theme E completion)
Long-deferred from Roadmap-7. The shipped v4.3 subset (Projects-tab
freshness glyph + autosync) is the lightweight slice; the full
`📋 Roadmap…` dialog with **Audit / Plan / Ship** tabs is still planned.
- **Audit**: parse ROADMAP.md, cross-reference against git history,
  surface stale entries promotable to ✅.
- **Plan**: insert a new "Roadmap N" skeleton through ProposalBridge.
- **Ship**: map `[Unreleased]` CHANGELOG bullets to active 🟡 entries
  via Jaccard similarity, batch-promote to ✅.
**Pickup hint:** `helpers/roadmap_parser.py` + `helpers/roadmap_patch.py`
already exist and are dogfood-validated. The dialog itself is the new work.
**Critical files:** `src/dialogs/roadmap_mgr.py` *(new)*, `helpers/roadmap_audit.py` *(new)*.

#### Theme C — Novice UX polish (small + audit)
v4.3 audited only AI/grounding surfaces. Roadmap-8 finishes the job.
- ✅ **Ship-now batch (6 items from v4.3 audit)**: Settings AI section
  scope labels + `num_ctx` de-jargoned to "Context window (tokens)" +
  grounding toggle relabeled "Attach code context"; doc-drafter "you can
  edit" placeholder/tooltip; ask-tab CLAUDE.md load indicator; gitignore
  AI Suggest source disclosure. Shipped 2026-07-28. (`src/dialogs/settings_ai.py`, `src/dialogs/doc_drafter.py`, `src/controllers/ask_tab.py`, `src/dialogs/shadow_links.py`)
- 🔮 **Full-UX audit across non-AI tabs** (Projects, Git, Doctor,
  Tasks): output → `memory/novice_gotchas_full.md` + triage list.
- 🔮 **Full menu / dialog visual rework**: overflowing checkbox lists,
  dense right-click menus, competing controls in single rows. Major
  rework; should land BEFORE multi-remote so new dialogs follow the
  standardised layout from day one.
**Critical files:** `src/dialogs/git_commit.py`, `src/dialogs/doc_drafter.py`,
`src/dialogs/settings.py`, Projects tab right-click menu.

---

### 💡 Stretch goals for Roadmap-8 (or slip to Roadmap-9)

#### Theme D — Multi-remote workflow
Generalise the GitHub-specific `GitHubSetupDialog` into a
provider-agnostic `RemoteSetupDialog(provider=…)` covering GitHub
(gh CLI), GitLab (glab CLI), and Codeberg (web-token or Forgejo CLI).
Add `RemotesManagerDialog` with checkboxes for selective `git push`.
**Recommend deferring until AFTER Theme C visual rework** so the new
dialog follows the standardised layout.
**Critical files:** `src/dialogs/remote_setup.py` *(new)*,
`src/dialogs/remotes_manager.py` *(new)*, `src/controllers/git_tab.py`,
`src/dialogs/settings.py`.

#### Theme E — Tool Manager extensions
Carry-overs from v4.7 + v4.8. None are urgent; each adds polish to
the existing Tool Manager dialog.
- 🔮 Multi-agent MCP status rows (Cursor / Codex / opencode detect)
- 🔮 Tokensave alternative install paths (Scoop / Cargo)
- 🔮 Tokensave channel management (stable / beta switching)
- 🔮 Codegraph auto-update notifier (mirror tokensave's update poller)
- 🔮 Codegraph filesystem-watcher daemon (tokensave parity)
- 🔮 "Uninstall + sweep all `.codegraph/` indexes" mode
- 🔮 Interactive `npx @colbymchenry/codegraph` spawn-console path

#### Theme F — Code health carry-over
Long-deferred refactors that don't have a forcing function. Address
opportunistically when touching the relevant code.
- 🔮 `mcp_config._render_block` CC reduction
- 🔮 `commit_messages.py` / `llm.py` complexity sweep
- 🔮 Unified sub-section parser, hidden subsection-ID anchors
- ✅ Doctor audit — per-directory severity tiers (looser caps for `scripts/`). Shipped Roadmap-9.
- ✅ Doctor audit CI integration (extract `_audit_project_tree` from Tk context). Advisory, non-gating, in the generated workflow. Shipped Roadmap-9.
- 🔮 `ai_tasks_ctrl.py` CHANGELOG drafter consolidation
- 🔮 `update_poller.py` codegraph health ingestion
- 🔮 Full dialog test coverage — 22 of 38 dialogs untested (v4.12 covered 4)
- ✅ `pytest-cov` minimum-threshold gate. Shipped v4.15.
- ✅ Workflow-call refactor for the three near-identical CI test jobs. Shipped Roadmap-9 Phase 3.
- ✅ Split `tests/smoke_test.py` into per-subsystem files. Shipped Roadmap-9 Phase 3.
- ✅ GUI git-client stderr fallback for the pre-COMMIT hook (G-K parity). Shipped Roadmap-9 Phase 3.

---

### 🌙 Long-tail (Roadmap-9+ or post-ship feedback)

#### Theme G — Doc-drafter quality model deepening
From the v4.4 cascade backlog:
- 🔮 Weighted suspicion model for truncation (replaces hard-boolean rules)
- 🔮 LocalAgent scratchpad budget cap per iteration
- 🔮 `BackendCapabilities` dataclass (replaces `backend_hint: bool`)
- 🔮 Edit-aware banner invalidation (only clears when rejected titles
  are actually edited away)
- 🔮 Multi-section ProposalBridge tabbed diff
- 🔮 LLM-based pre-flight section selector (deferred from v3 Theme D)
- 🔮 Parallel grounding-block construction via `concurrent.futures`
- 🔮 Per-recipe body-cap tuning per backend
- 🔮 Per-feature grounding checkboxes / dropdown menu reorganization

#### Theme H — Agent architecture / external IDE integration
- 🔮 Claude Agent SDK migration spike (revisit ONLY if real usage shows
  print-mode CLI users hit a quality ceiling)
- 🧊 **Visual Studio 2022 integration — PARKED by decision (2026-08-26),
  not blocked.** Roadmap-12 shipped VS *Code* integration instead, and
  that turned out to need no C# at all: VS Code speaks MCP natively, so
  the project's own `.mcp.json` already serves both the Claude Code
  extension and Copilot. VS 2022 has no native MCP, so it is the only
  target that would still need the original companion-REST-API + VSIX
  architecture.
  **De-risked if it is ever revived:** Roadmap-12's `src/cli.py` already
  provides the stable JSON contract such a companion server would
  serve — envelope with `schema_version`/`cli_version`, semantic exit
  codes, explicit `--project` — so the remaining work is the C# VSIX and
  a local HTTP shim over an interface that already exists and is tested.
  **Why parked:** VS Code is where the tooling ecosystem is, and the
  user does not want to install or maintain VS 2022 for this. Revive
  only on a concrete need, not on symmetry.
- 🔮 GitHub-issues mirror for backlog items (1-way push from
  `memory/roadmap_backlog.md`)
- 🔮 "🤖 Use Claude to fill in tests" button on Test Manager Tab 4
  (LLM token cost concern; needs design)
- 🔮 Continuous PR-checklist sync (file-watcher; race-condition risk)
- 🔮 Per-test (not per-file) granularity in Test Manager Tab 1
- 🔮 Mtime-based stale-test detection (Tab 3 third signal)
- 🔮 PowerShell one-liner bootstrap installer for tokensave
- 🔮 CodeGraph project-local MCP wiring (`--location=local`)
- 🔮 Persistent "auto-reindex next time" preference for codegraph
- 🔮 Settings UI for `memory_paths` / per-key path config fields

#### Theme I — Worktree + daemon lifecycle
Cleaning up a Claude Code worktree is manual, confusing, and undocumented —
yet the Manager already solves the same problem shape for CodeGraph. Both
items below come out of a real cleanup on 2026-08-19 that took several
rounds of trial and error to get right.
- ✅ tokensave daemon list/stop, mirroring `CodegraphDaemonManagerDialog`.
  Shipped Roadmap-10 (`f7d85b3`) as `helpers/tokensave_daemon.py` +
  `dialogs/tokensave_daemon_manager.py`. Went further than this entry asked:
  attribution is three-state (attributed / ambiguous / unattributed) rather
  than a guess, because a server that attaches to an already-open database
  does not restamp the `-shm` — so no match is the expected case for a second
  server on one project, not a failure to report as one
- ✅ Worktree cleanup surface. Shipped Roadmap-10 as
  `helpers/worktree_cleanup.py`, wired into the Tasks tab. `remove_worktree`
  treats the deregistered-but-not-deleted half-state as normal, and
  `classify_lock` names the likely holder from the stderr — explicitly
  "EVIDENCE ONLY — never a decision input"

---

### 📝 Roadmap-8 step-0 (suggested cleanup PR)

Before Theme A/B/C work, ship a small bounded warm-up PR addressing
specific debt — sets the tone for Roadmap-8 as "incremental quality +
features mixed together" rather than "cleanup phase + feature phase":

1. **Sync PR sum-bug fix** (Theme A first item; ~30 min)
2. **Add tests for ONE high-touch untested file** — likely
   `helpers/commit_messages.py` or `controllers/git_tab.py` since both
   are touched by most rounds. Use Test Manager Tab 4 → "Subprocess-bound"
   template. ~1 hour.
3. **Optionally split ONE high-CC function** — only if you find
   yourself getting lost in `agent.py:run()` (CC=17) or similar.
   Skip if not blocking.

Single PR, three concrete wins. Then move to whichever Theme letter
you've picked.

---

## Major direction: local AI assistant integration

The manager is growing into a **propose-only AI assistant** for project maintenance. AI suggestions never auto-apply — every change waits for the user to click Apply.

### Inference engine: Ollama (recommended) or LM Studio

The manager talks to local AI through an OpenAI-compatible HTTP API. Settings → AI lets you point at:

- **Ollama** (recommended for scripted / agentic workflows) — runs as a Windows service, exposes `http://localhost:11434/v1`, has a built-in model package manager
- **LM Studio** — friendlier GUI for interactive use, exposes `http://localhost:1234/v1`
- **Anthropic Claude** (cloud API) — fastest, highest quality, ~$0.0005/commit
- **Any OpenAI-compatible server** — vLLM, llama.cpp's `llama-server`, LocalAI, etc.

### Model recommendations

For agentic / custodial work, you want **non-reasoning instruction-tuned** models with native tool calling:

| Model | Pull command | Best for |
|---|---|---|
| `qwen2.5-coder:14b` | `ollama pull qwen2.5-coder:14b` | Code review, diff analysis, refactor suggestions |
| `qwen2.5:14b` | `ollama pull qwen2.5:14b` | General Q&A, CHANGELOG drafting, tool orchestration |
| `mistral-nemo:12b` | `ollama pull mistral-nemo:12b` | Whole-project Q&A (128k context window) |
| `llama3.1:8b` | `ollama pull llama3.1:8b` | Fast + reliable tool calling |
| Anthropic `claude-haiku-4-5` | (Anthropic API key) | Cloud — fastest, best quality, tiny cost |

**Avoid reasoning models** (Qwen 3.5, DeepSeek-R1, anything with "reasoning" in the name) for this use case — they spend 30-60+ seconds "thinking" before producing output, which often exceeds the manager's per-request timeout.

---

## Staged AI features

### ✅ Stage 0 — Smart commit message generation. Shipped 2026-05-23. Details in CHANGELOG.md.

### ✅ Stage 1 — AI Code Review panel. Shipped 2026-05-23. Details in CHANGELOG.md.

### ✅ Stage 2 — Project Q&A chat with tool calling (Ask tab). Shipped 2026-05-23. Details in CHANGELOG.md.

### ✅ Stage 3 — CHANGELOG drafter. Shipped 2026-05-24. Details in CHANGELOG.md.

### ✅ Stage 4 — Refactor scout. Shipped 2026-05-24. Details in CHANGELOG.md.

### 💭 Stage 5 — Limited autonomous mode
*Status: considering, revisit after Stages 1-4 ship*

Adds opt-in autonomous execution for specific tool categories (e.g. "auto-write CHANGELOG without asking"). Per-tool allow/deny configuration in Settings. Session-level kill switch. Audit log of every autonomous action. **Not committed** — only revisited after lived experience with propose-only confirms the workflows are valuable.

---

### 🟡 Stage 6 — Workflow accelerators
*Status: PR draft + pre-commit hook shipped; release narrative still planned*

Bundles three commit/release workflow features that share the same "AI drafts → user approves → manager applies" pattern:

- **PR description generator** ✅ — Shipped Roadmap-1 / extended Roadmap-5. Details in CHANGELOG.md.
- **Pre-commit AI review hook** ✅ — Shipped Roadmap-2 P5b. Details in CHANGELOG.md.
- **Release-notes narrative writer** *(planned)* — Extends Release Wizard with an AI-generated summary paragraph above the bullet list ("This release focuses on X and Y…"). Drafts inside the existing wizard textarea so the user can edit before publishing. `helpers/changelog_patch.py:insert_changelog_release` is already wired into ReleaseWizard's publish path, so the narrative just needs to fit into the existing notes string before insertion.

### 💭 Stage 7 — Quality assurance suite
*Status: considering*

Audit-focused features that consume the manager's full tokensave catalogue:

- **Test gap analyzer** — `tokensave_test_map` + `tokensave_doc_coverage` → AI proposes specific test cases for untested public symbols. Outputs as a checklist; "Generate test stub" button per item drafts a pytest skeleton via ProposalDialog.
- **Documentation freshness checker** — AI compares each `.md` doc against current code (via tokensave_search on symbols mentioned in docs). Flags stale references, missing entries, and code-doc mismatches.
- **Dependency / license audit** — Reads `requirements.txt` / `pyproject.toml` / `package.json`. AI summarises each dependency's purpose, license, and any obvious version-bump risks. Local-model-friendly (no cloud calls needed — the AI is just summarising local file contents).
- **Secret leak scanner** — Runs on staged diff before commit (or as a standalone scan over the working tree). AI flags likely API keys, tokens, passwords, private URLs. Pairs naturally with the pre-commit hook from Stage 6.

### 💭 Stage 8 — Knowledge management
*Status: considering, longest payoff horizon*

Turns the manager into a project-memory tool:

- **Decision log** — Right-click → 📓 Record a decision… AI prompts you for context ("what choice did you make? what were the alternatives? why?"), drafts a `docs/DECISIONS.md` entry, ProposalDialog confirms. Future agents read this file as context for "why is the code like this" questions.
- **FAQ extractor** — AI reads commit messages + PR descriptions + CHANGELOG + issue templates, extracts recurring patterns into a `docs/FAQ.md`. Re-run periodically to keep it fresh.
- **Cross-project pattern library** — Manager learns recurring code patterns across ALL your indexed projects ("you keep writing variants of this XML parser"). Suggests extracting shared utilities. Cross-project tokensave_similar.

---

## Code-health backlog

### ✅ Roadmap-2 — Anti-monolith governance + Phases 0–5b. Shipped 2026-05-24. Details in CHANGELOG.md.

### ✅ Roadmap-3 — Code-health sweep (Phases 1–6). Shipped 2026-05-24. Details in CHANGELOG.md.

Remaining 🔮 items from the Roadmap-3 Doctor snapshot (promote when touching the affected code):

**Helper complexity:**
- 🔮 `helpers/git.py` `_format_git_status_cell`=16
- 🔮 `helpers/project_discovery.py` `find_projects`=16
- 🔮 `helpers/scaffold.py` `_scaffold_git_hook`=14
- 🔮 `helpers/gitignore.py` `_ensure_gitignore`=13
- 🔮 `helpers/release.py` `_classify_commits_for_changelog`=12, `_suggest_bump_kind`=11
- 🔮 `helpers/shadow_links.py` `remove_shadow_links`=11

**Controllers / dialogs:**
- 🔮 `controllers/projects_tab.py` class 44 methods (over 40 even after Round 5's 9 extractions) + `__init__` 109 lines + `rebuild_tree` complexity 13. Diminishing returns on further extraction; consider grandfathering via `doctor_skip_monolith_paths` if no clean further split exists.
- 🔮 `controllers/snippets.py` `_on_snippet_saved`=11
- 🔮 `dialogs/mcp_config.py` `_apply`=11
- 🔮 `dialogs/ollama_model_mgr.py` `_fetch_context_length`=12, `_worker`=12
- 🔮 `dialogs/release_wizard.py` `_refresh_artefact_preview`=15
- 🔮 `dialogs/gitignore.py` `_on_save`=12
- 🔮 `dialogs/ai_code_review.py` `_render_review`=11

**Agent / app pre-existing (do-not-touch during feature work):**
- 🔮 `agent.py` `run()`=18, `_rescue_tool_call_from_content`=19/101 lines, `_run_anthropic_oneshot`=20
- 🔮 `agent_tools.py` `_suggest_paths_for_missing_file`=11, `_read_file`=13, `_runner`=17
- 🔮 `app.py` `_check_config`=14, `worker`=14

### 💭 Genuine dead-code cleanup in `src/agent_tools.py` (10-minute pass)
Three functions look genuinely unused (grep-verified, NOT Tk-callback false positives):
- `_read_file_range` at `agent_tools.py:218` — superseded by inline handling in the `read_file` tool handler. **Verify** no caller remains, then delete.
- `_suggest_paths_for_missing_file` at `agent_tools.py:249` — docstring claims it's called from `read_file`'s error path; verify the wiring still routes through it.
- `_slim_tokensave_context` at `agent_tools.py:452` — verify the `tokensave_context` tool handler still calls it.

### Stage 2 (Ask-tab agent) usability refinements

✅ Tool-call deduplication, loop-stall surfacing, `git_log` default — Shipped Roadmap-3 Phase 5. Details in CHANGELOG.md.

- 🔮 **Final-message streaming.** Still planned. Currently the assistant's final answer arrives as one chunk at the end of the loop. Streaming the final-turn tokens would make long answers feel responsive. Non-streaming tool-call turns is correct — they're structured JSON.

### 💭 Pre-commit AI review — Claude Code Stop-hook variant

When Roadmap-2 Phase 5b shipped the pre-commit AI review hook, we considered three variants: git pre-commit hook only / Claude Code Stop hook only / both. We went with **git pre-commit hook only** after weighing trade-offs:

- **Git pre-commit hook** fires at the single moment that matters (a commit is about to land), reviews exactly `git diff --cached` (no ambiguity about what's being reviewed), produces one signal per commit, and can actually block. Works for human changes too, not just Claude-driven ones.
- **Claude Code Stop hook** fires on EVERY Claude turn — including tiny ones and non-code ones — doesn't naturally know which files Claude touched vs. what was already dirty, can't block git operations anyway, and is the fastest path to "user disables the hook after a week of false positives."

The git hook covers ~95% of the safety value with cleaner semantics. Revisit only if real-world usage uncovers a specific gap the pre-commit hook can't fill.

### Stage 0 (commit-message generation) quality refinements

✅ `min_diff_lines` gate lowered (30 → 10), strategy badge UI — Shipped Roadmap-3 Phase 5. Details in CHANGELOG.md.

- 🔮 **File-name fallback is too generic for `docs/upstream-issues/`-style paths.** The current heuristic produces "docs: update documentation" when ALL changed files are markdown — a `_SCOPE_PATTERNS` addition keyed off `docs/upstream-issues/<name>.md` → `docs(upstream): <name>` would catch this class.

### ✅ Skill awareness / prompting — catalog shipped. Shipped Roadmap-3 Phase 3, 2026-05-24. Details in CHANGELOG.md.

Remaining design space (not yet committed):

- **Workflow-moment prompts** — Context-aware nudges at specific Git-tab actions (e.g. before clicking Release… → prompt to run `consolidate-memory`). Risk: notification fatigue. Mitigation: per-prompt opt-out in `cfg.raw["skill_prompt_suppressed"]`.
- **Last-used tracking** — Per skill, per project, write a timestamp to `cfg.raw["skill_last_used"]`. Surface "It's been 30 days since `consolidate-memory` ran" as a passive footer indicator.
- **Right-click → "Suggest skill for this project"** — Manager scans recent git activity / file changes and proposes 1–3 relevant skills with rationale.
- **Workflow bundles** — Curate "Pre-PR", "Pre-release", "End-of-roadmap" bundles chaining multiple skills.

### ✅ Draft PR refinements (Roadmap-3 Phase 2 — all shipped). Shipped 2026-05-24. Details in CHANGELOG.md.

### ✅ File upstream tokensave issues (2026-05-25)
All four filed and closed:
- #87 Windows dual-path indexing (path-normalization bug)
- #82 `tokensave_health details=true` sub-score breakdown
- #83 `tokensave_redundancy` AST-level functional-duplication detector
- #81 `tokensave install --agent claude` path-with-spaces quoting bug

---

## Open ideas (no stage yet)

Smaller / exploratory ideas that don't justify a full stage:

- **Local-only mode flag** — refuses Anthropic/OpenAI cloud providers; only allows Ollama/LM Studio. Hardware-enforced privacy guarantee.
- **Diff sanitizer** — strips API keys, tokens, private URLs from any text sent to cloud AI providers (silent for local since data never leaves).
- **Natural-language tokensave query** — chat box that turns "show me everything that calls foo and was modified this week" into composed tokensave queries.
- **AI-tagged project categories** — auto-assign project categories based on README/code analysis when the user hasn't set one.
- **Commit message dialog AI explanation** — tooltip / expandable panel showing what the AI based its suggestion on (which CHANGELOG bullets matched, which diff content was emphasised).
- **Multilingual support** — generate commit messages / CHANGELOG / docs in a user-preferred language.
- **Retire this repository's own `BASIC_INSTRUCTIONS.md` (decided 2026-10-11: leave as is for now).** The fleet-wide retirement of the middle hop shipped (new projects wire `CLAUDE.md → @project-baseline.md`; "Move into CLAUDE.md…" folds an existing file in), but this repo was deliberately NOT migrated. Its `CLAUDE.md` is a one-line include whose comment records the design: *zero duplication, nothing to drift*. Running the migration here would leave the ~72 KB `BASIC_INSTRUCTIONS.md` in place, still cited by name from **41 files** (34 code, 7 docs) but no longer loaded, so an edit there would silently do nothing. Nothing is broken today: the chain resolves. **The real fix is a rename, not a migration:** `git mv BASIC_INSTRUCTIONS.md CLAUDE.md` and delete the one-line wrapper (its comment already says to). The original reason not to, that the scaffolder emits that filename, no longer holds. What the ripple involves, measured 2026-10-11: about a dozen source comments and one prompt that cite "BASIC_INSTRUCTIONS Rule A / Rule H" for this repo's own caps (`ask_tab.py`, `doctor_ctrl.py`, `doctor_rules.py`, `refactor_scout.py` ×2, `mcp_agents.py`, `instructions_split.py`); ~23 mentions in `docs/`; `tests/test_architecture_doc.py`; and the maintainer's memory notes. Treat it as an `instructions_split`-style population-moving operation (rule D1e): run `scan_mentions` first, check every hand-kept covered list and file-keyed guard, and separate mentions that mean *this repo's rules file* from those that mean the BASIC *convention* for other projects (the posture code, test fixtures), which stay. Do it as its own change, not bundled.
- **Release hardening, ported from OpenChem Studio (in progress).** Shipped: changelog fragments (tool, Release Wizard) and three fleet lessons (`release-hardening`, `changelog-fragments`, `installer-and-user-data`). Also shipped: opt-in starter files (`templates/release/`, adopted with `scripts/adopt_release.py`; the integrity-manifest starter is not done, because it depends on the packager). Shipped for this repo's own release: settings in the user-data folder with a copy-verify-never-overwrite migration (`config_home`), help compiled into the GUI exe (read-only in a build, files in a checkout), one version source with a contract test, a frozen-exe smoke harness distinct from `smoke_runner.py` (`helpers/frozen_smoke.py`), a versioned archive with `SHA256SUMS.txt` (`helpers/release_zip.py`), the Help documents compiled to a read-only HTML page that the Help tab opens in a build and `docs\help.html` ships (`helpers/markdown_html.py`), a draft-only tag-triggered release workflow (`.github/workflows/release.yml`; the Release Wizard stops after the push when a project has one), and a per-user Inno Setup installer for all three executables, built from the validated zip and tested by really installing, upgrading and uninstalling a test build (`helpers/installer*.py`, `packaging/`; unsigned, all-users path untested). Open, in order: `build.ps1 -Release` (dirty-tree refusal, the exe version resource, the smoke and the zip run for real, `RELEASE_CONTENTS.md` and its guard); OpenChem's own instruction-chain migration, now unblocked because its PR #432 merged.
- **Two-click release (shipped for projects whose workflow drafts from a tag).** `helpers/release_run.py` + `dialogs/release_run_dialog.py`. Next: the same window for projects that build on this PC (PolyScour, Timed-Shutdown).

Promote any of these to "Considering" / "Planned" when you find yourself needing them more than a few times.

---

## Architectural rules (locked, apply to all stages)

These principles govern every AI feature added to the manager:

1. **Propose-only by default.** Every write action goes through `ProposalDialog` with a visible diff and explicit Apply / Reject. Stage 5 may add narrow opt-in autonomy, but that's a deliberate choice the user makes, never the default.

2. **No new heavy dependencies.** The agent loop is ~150 lines of stdlib Python. NO LangChain, NO LlamaIndex, NO OpenAI-Agents-SDK. The manager already speaks OpenAI-compatible HTTP via `urllib.request`; we extend that, we don't replace it.

3. **Tools live in a single registry.** All tools the agent can call are defined in `src/agent_tools.py` with a `ToolSpec` dataclass (name, description, JSON Schema for arguments, handler function, `is_write` flag). Adding a new tool means adding one entry — no scattered tool definitions.

4. **Write tools are explicit.** `ToolSpec(is_write=True)` triggers the ProposalDialog gate. Read tools execute directly. Mis-labelling a write tool as read is a security defect.

5. **No external retrieval / RAG / embeddings in v1.** tokensave IS the retrieval layer. The agent calls `tokensave_search` and `tokensave_context` as tools; the model decides what to query. Adding embeddings later is non-breaking but won't be done until tokensave's coverage is shown to be insufficient.

6. **Agent loops are bounded.** Every `LocalAgent.run()` has a `max_iterations` cap (default 8). If hit, the agent stops with a clear "iteration cap reached" error rather than spinning forever.

7. **All AI calls are cancellable.** Async with spinner pattern (same as commit-message generation). A Stop button always exists; cancellation never orphans threads or leaks Word/COM processes.

---

## Non-goals

To be explicit about what we're NOT building:

- **Multi-agent coordination** — single agent per task, no swarm patterns
- **Web search / external API tool calls** — purely local + project-scoped
- **Long-running background daemons** — every AI task is user-initiated
- **Conversation persistence across sessions** — chat history clears when you close the Ask tab. Could add later but not v1.
- **Voice / image input** — text-only

---

## Status updates

This file is updated whenever a stage ships or its design materially changes.

**Last updated: 2026-07-28** — Roadmap-8 in progress on branch `Roadmap-8` (PR pending). Shipped so far:
- Theme A Step-0 sum-bug: Sync PR Checklist no longer N-folds suite count
- Theme C Ship-now batch: 6 novice-clarity fixes across AI surfaces (Settings scope notes, num_ctx label, grounding → "Attach code context", doc-drafter hint, ask-tab CLAUDE.md indicator, gitignore source disclosure)
- god-file splits: SettingsDialog → PathsSection/CodegraphSection/AISection; help-tab 22 topic renderers → topic modules; doc_drafter helpers 2683 lines → 5 family modules; doc-drafter dialog 1858 → 1336 lines
- Commit-request handoff: external tools (Claude Code) can propose commits via `.tokensave-manager/commit_request.json`; manager shows 🤝 banner
- Shadow links SL1+SL4 (persist ext maps), SL5 (unindexed scanner), SL6 (GZDoom defaults), NTFS preflight — Roadmap-9 items landed early
- Tokensave v7.8.1 integration: 5 new prompts snippets, commit_context enrichment in Suggest, help-tab project.json note
- Bug fixes: pseudo-diff for all-new-file repos, Draft PR right-click menu (`_git_path` → `get_path()`)
- 11 new test files (test_ask_tab, test_doc_drafter×7, test_help_topics×3, test_shadowlinks); suite ~986 → ~1010+
- Quality signal 7927 → 8106; CI `actions/checkout` → v5

**Last updated: 2026-05-27** — Roadmap-7 shipped via the cascade plan (rounds v3 → v4.13, 13 rounds on the `Roadmap-7` branch). Themes A–E all ✅. Highlights:
- v3–v4 doc-drafter hardening + multi-section + alignment-aware generic short-circuit
- v4.1 codegraph parallel grounding + tiered alignment scoring
- v4.2 grounding everywhere (commit/PR/review/Ask/doc-drafter) + master toggle
- v4.3 codegraph freshness UX (autosync + health glyph) + novice-gotcha audit + persistent backlog memory
- v4.4 Gemini critique remediation (G1–G6)
- v4.5 "Make Private" + "Scrub from History" privacy feature + full markdown sweep
- v4.6 per-feature grounding toggles (commit OFF, PR ON) + Draft PR CLI-path grounding via temp-file handoff + grounding visibility badge
- v4.7 CodeGraph MCP wiring from the manager (auto + per-agent picker + uninstall + status detection)
- v4.8 Tool Manager dialog — unified install/update/uninstall lifecycle for tokensave + codegraph with Gemini-fix hardening (G-A through G-G)
- v4.9 Smoke Tests dialog (Help tab → 🧪 Run Smoke Tests, streams colour-coded output)
- v4.10 UX hardening — full window chrome on all 26 sub-dialogs; `bind_mousewheel` utility wired to every Canvas-using dialog; Scrub History scrollable/collapsible file picker; auto-restore of `origin` remote after filter-repo history scrub; `skip_stale_check` parameter ends the untrack→commit→recheck infinite loop
- v4.11 CI integration — Generate GitHub Actions button + pre-push hook toggle in Run Checks dialog; new `helpers/quality_checks.py` Tk-free runner; pre-push hook only blocks on deterministic checks (syntax + pyflakes), doctor stays local
- v4.12 pytest suite + CI gating + lazy path constants — 290 tests, conftest.py with V-A through V-M fixtures (tk_root session-scoped, wait_for event-loop-driving, patch_after AfterHarness, fake_home, mock_config), three-tier CI (`test-warn` / `test-gate` / `test-postmerge`), G-L pre-flight test catches future module-level `expanduser` regressions
- v4.13 Test Manager + PR checklist sync — 4-tab dialog (Run+View / Coverage Gaps / Stale Tests / Scaffold) replaces the smoke-test button; new `helpers/test_discovery.py` + `helpers/test_scaffold.py` + `helpers/pr_checklist.py`; V-A stdin-piped `gh api ... --input -` for safe PR body edits; V-B `.tokensave-manager/` cache namespace; 63 new tests (353 total); deferred items grouped into 8 themed Roadmap-8 buckets above

Cascade plan: `~/.claude/plans/write-a-comprehensive-plan-elegant-cascade.md`. Roadmap-8 section opened above.

✅ **2026-05-25** — Roadmap-6 shipped. Highlights: code-health audit + remediation; commit-message scope fix; `mcp_config._apply` CC reduction; Ask tab final-message streaming; gitignore AI Suggest. Details in CHANGELOG.md.

✅ **2026-05-25 (earlier)** — Roadmap-5 initial ship. Highlights: Claude CLI model selector; pre-commit hook hang fix (Opus → Haiku); commit-message Claude CLI parity; Draft PR direct GitHub PR creation. Details in CHANGELOG.md.

✅ **2026-05-24** — Roadmap-3 shipped in full (Phases 1–6). Details in CHANGELOG.md.

✅ **2026-05-24** — Roadmap-2 shipped in full (Phases 0–5b). Details in CHANGELOG.md.

✅ **2026-05-23** — Stages 0, 1, and 2 (smart commit messages, AI Code Review, Ask tab) shipped. Ollama Model Manager, Upgrade tokensave, MCP Integration configurator also shipped. Details in CHANGELOG.md.
