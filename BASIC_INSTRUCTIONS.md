# TokenSave Manager — Basic Instructions

@project-baseline.md

---

## Working Rules for Claude

This section is **load-bearing** and is read first when this file is `@`-included
into a session. The rules below are operational, not aspirational — every one
traces back to a real recurring failure mode in past Claude Code sessions on
this codebase.

### A. Anti-monolith caps (soft limits with exception protocol)

| Cap | Threshold | Notes |
|---|---|---|
| File length | **aim for ≤1000 lines; Doctor warns at 1500** | Files between 1000–1500 are an aspirational target, not an audit failure. Above 1500 → propose a split. UI/layout files exempt (see carve-out) |
| Method length | **150 lines** | Logic methods only; declarative layout exempt if complexity ≤ 3 |
| Class method count | **40 direct methods** | AST count of direct `FunctionDef` / `AsyncFunctionDef` children of `ClassDef`; nested defs, decorators, lambdas don't count |
| Cyclomatic complexity | **18** | On the semantics frozen below, which count `and`/`or` — that runs ~30% above standard cyclomatic, so 18 here is ~13 on the usual scale |

**Complexity semantics** (frozen here, and implemented by `helpers/doctor_rules._cyclomatic_complexity`, which is what Doctor, the pre-push hook and CI actually run):
- Each `if` / `elif` / `for` / `while` / `except` adds 1
- Each `and` / `or` short-circuit adds 1
- Each `match` arm adds 1
- Comprehensions with conditions add 1 per `if` clause
- Nested function definitions do NOT recursively contribute to the outer function's score (they have their own)

**Layout-method carve-out (hybrid: naming + complexity, not name alone)** — a method qualifies for the 100-line exemption when **both** hold:
- Name pattern: `_build_ui`, `_build_*`, `_populate_*`, `_render_*`, `_layout_*` — broadly any method whose primary purpose is widget construction
- Cyclomatic complexity ≤ 3

Naming alone never grants immunity. A 200-line `_build_database_section` with 8 branches still violates the cap. Split UI by **semantic grouping** (wizard step, panel, section) — never by arbitrary geometry chunks (`_build_top_left_row`, `_build_footer_padding_frame` are anti-patterns).

**Exception protocol** — three escape hatches:
1. **Temporary exceedance** during an in-progress extraction is fine; the final committed state should trend downward.
2. **Grandfathered files** stay on the list in `cfg.raw["doctor_skip_monolith_paths"]` (e.g. `src/tokensave-wrapper.py` — intentionally single-file).
3. **Explicit override**: a top-of-file comment with a concrete rationale: `# anti-monolith: exempt — generated parser table; splitting harms readability`. Doctor's audit requires a non-empty rationale string after the `—`.

**When you would violate a cap**, state it explicitly to the user before writing code: *"This change would push `git_tab.py` past 1,500 lines; recommend extracting the branch-management cluster first."* Do not silently violate. Do not auto-fan-out into multi-file refactors without approval (see Rule F).

### B. Documentation discipline on big changes

"Big change" = any of:
- adds ≥1 new file under `src/`
- renames a class or public function
- adds a new tab/dialog/controller
- touches the import graph (new helper, new dialog, new controller)
- changes the `manager-config.json` schema (new key, renamed key, changed default — these are de-facto public contract)
- changes `cfg.raw` keys read by multiple modules (silent architecture drift risk)
- changes the threading model (new background thread, new `after(...)` bridge, new event/lock)
- changes a persistence format (`.gitignore` layout, `CHANGELOG.md` anchors, `.claude/settings.json` hook shape)

For any big change, in the SAME commit you must update:
- `CHANGELOG.md` — entry under `[Unreleased]` with one-line summary (a `changelog.d/` fragment, not a direct edit)
- `README.md` — a user-visible feature or behaviour change goes in a `readme.d/` fragment, never a direct
  edit, so two PRs documenting one section cannot conflict (`python scripts/readme_fragments.py targets` /
  `new` / `check`; rules in `readme.d/README.md`). `build` folds them in when a release is prepared
- `docs/ARCHITECTURE.md` — if file count, controller list, or helper list changed
- `BASIC_INSTRUCTIONS.md` — if a new project-rule emerged
- `docs/ROADMAP.md` — mark items shipped, add follow-ups

Verification gate: *"What docs did I touch?"* — if the answer is "none" and the change was big, the change is incomplete.

### C. Tokensave-first exploration

- Reading code to answer a question? Use `tokensave_context` first. Don't use Read/Glob/Grep for code research when tokensave is available (see global `~/.claude/CLAUDE.md`).
- Before deleting "unused" code: grep-verify. Tk-callback false positives are documented in `~/.claude/projects/D--Claude-Co-worker-Token-Save-Manager-Source/memory/tokensave_python_false_positives.md`.
- **When tokensave releases a new version**: run the integration check BEFORE merging manager changes. Sequence: (1) `tokensave upgrade`, (2) `git pull` this repo, (3) Settings → "🔍 Check integration" or `python scripts/check_tokensave_integration.py`, (4) copy the "🔄 Integration audit" snippet from the Reference tab and run it in a Claude Code CLI session. See `docs/UPGRADE_INTEGRATION.md` for the full workflow.

### D. Project guard-rails (the high-impact subset)

These are the rules whose violation causes silent breakage. Every controller and dialog in this project obeys them:

- **`ManagerConfig` contract**: never snapshot derived values in `__init__`. Read `self._cfg.X` at execution time. Settings saves rebind via `cfg.refresh_derived()` and stale snapshots would silently return wrong values.
- **All Windows `subprocess.Popen` calls** must pass `creationflags=CREATE_NO_WINDOW`. Without it, a console window flickers briefly every invocation.
- **All Tk widget mutations from background threads** go through `self.after(0, ...)` with a `winfo_exists()` guard. Direct widget calls from threads will crash.
- **Controllers import dialogs directly**; cross-dialog deps (e.g. `McpStatusSection` opening `MCPConfigDialog`) use **lazy in-handler imports** to avoid module-load cycles.
- **`helpers/` never imports from `controllers/` or `dialogs/`** (no upward imports). Acyclic import graph is a verified invariant.

### D1b. MCP posture: derived, never stored — and unknown is never false

Three rules, each paid for by a shipped defect. They govern anything that
summarises MCP state (`helpers/mcp_posture.py`, the overview panel, Doctor
rules, any future badge).

- **Posture is derived at render time, never stored.** No config key
  records "this machine is independent". A retirement flag records an
  *intent*; the file records a *fact*; `lifecycle_state(fact, intent)` is
  the only place they combine, and `RETURNED` — retired, yet back — is a
  real state that a stored summary would have erased. It happened here:
  `mcp_user_scope_retired: true` with the entry present again.
- **Serviceability is machine-wide; tier is not.** A project's own config
  can never say whether that project is served, because a fallback
  elsewhere decides it. `tier` describes the project; `service_of(tier,
  fallback)` decides the badge. Rendering a badge from `tier` puts a green
  checkmark on a project served by nothing.
- **Unknown is never false.** Verdicts are three-valued and each source
  carries a read status. A green summary requires every input to have been
  read successfully — the dialog has already shipped
  "13 bound · 13 approved · 0 still to bind" on a machine where three
  were never trusted.

Corollary for aggregates: canonicalise and deduplicate project roots
(`normalize_project_key`) BEFORE counting. `independent` and `covered` are
population properties, so one directory reached through two search roots is
a wrong denominator, not a cosmetic duplicate.

### D1c. Instructions: reach is derived, and it is never called "loaded"

Three rules, each paid for by a measured defect across eighteen projects.
They govern `helpers/instructions_posture.py`, `helpers/instructions_wiring.py`,
`dialogs/instructions_overview.py` and `doctor_rules.audit_instructions`.

- **Carriage is not reach.** `carriage` is what a project's files DECLARE; `reach`
  is what the chain from `CLAUDE.md` actually resolves to. Claude Code reads
  `CLAUDE.md` and nothing else automatically, so a correct `@project-baseline.md`
  inside an unlinked `BASIC_INSTRUCTIONS.md` loads in no session at all. Eleven of
  eighteen projects were in exactly that state. A badge rendered from `carriage`
  puts a green tick on every one of them.
- **The claim is "the chain resolves", never "the baseline loaded".** The Manager
  reads files; it has no session to observe. The positive constant is
  `REACH_RESOLVED`, deliberately not `REACH_LOADED` — a UI-string convention
  drifts, a constant name travels to every call site. This is the Roadmap-11
  mistake (a file-content verdict rendered as effective scope) in a new place.
- **Stale is identity, not filename.** Compare canonical resolved paths, so the
  same file spelled differently is one baseline and a matching basename elsewhere
  is another. The substring test this replaced could not see a pointer at a moved
  `template_dir`, and matched the filename in ordinary prose.

**Resolving is not loading, and the baseline is a COPY, not a pointer.** Claude Code loaded no absolute baseline include here: outside the project it needs a per-project approval the desktop app never asks for, and a backslash or unescaped space is not parsed at all (canaries, 2026-09-13). So each project commits `project-baseline.md`, a Manager copy with a sha header (`helpers/baseline_copy.py`), and `delivery` is what turns a row green. `reached_baseline` stays a PATH; `baseline_match` is the content fact. An approved external include is still localized. The writer copies, verifies, THEN repoints, and every repoint is compare-and-apply.

**A file the Manager writes follows its referrer into or out of git** (`helpers/ignore_alignment.py`). A repo that ignores `CLAUDE.md` keeps its instructions local, and KicomAI was left with a committable copy and `docs/LESSONS.md`. Git's `ls-files`/`check-ignore` decide, never our pattern reading; only `.gitignore` is written; untracking, un-ignoring and anything unknown are reported, never done.

**Parser scope is wider than repair scope, on purpose.** The classifier resolves a
bounded general include graph; the writer produces exactly two topologies, chosen by
what the project already has: `CLAUDE.md → @project-baseline.md` for anything wired
from scratch, and `CLAUDE.md → @BASIC_INSTRUCTIONS.md → @project-baseline.md` for a
project that already carries a BASIC file (preserved, not preferred). Resolving broadly
is what stops the panel offering a "fix" to a project that already works through
its own valid chain — a fix that would add a SECOND path to the same baseline.
Do not collapse the two.

**Retiring the middle hop is a splice, not a merge** (`helpers/instructions_migrate.py`). BASIC's text replaces the one line that included it, so Claude loads the same text in the same order; BASIC itself is left in place. Measured before it was built: of 14 projects on the three-file chain, **11 hold authored rules in BASIC** (up to 70,947 B) and only 3 the untouched template, so "mostly a rename" was a guess the fleet contradicted. An untouched template is never pasted into a working CLAUDE.md. Offered per project, never in bulk, because it moves text a person wrote.

**The writer never deletes and never rewrites authored prose.** An obsolete direct
include is reported (`ADVISORY_DOUBLE_LOAD`), not removed. A project whose
`CLAUDE.md` tells the agent to reach for Grep first keeps saying so after wiring;
which rule wins is an editorial decision. Duplicate directives are refused rather
than half-repaired.

**Canonical thresholds (rule H).** Review heuristics, NOT correctness verdicts — a
project may intentionally carry a large always-loaded file, and these name a cost:

| Threshold | Meaning |
|---|---|
| **50,000 B** resolved chain | large enough to review |
| **200,000 B** | large enough to strongly consider splitting |

Evaluated on **bytes**. The token figure beside them is a byte/4 estimate and must
never gate anything. Defined once in `helpers/doctor_rules.py`.

### D1d. Diagnostics: what we RUN is a finding; what we RECEIVE is an observation

The line that governs `helpers/headless_analyzers.py`, `helpers/observations.py`,
`vscode-extension/src/observations.ts` and `doctor_rules.audit_observations`.

> **A producer the Manager RUNS and PARSES emits `findings`. A verdict the
> Manager RECEIVES already-rendered is an `observation`.**

Not "our rules versus their rules" — the Manager does not own pyflakes' rules
either. It owns the **mapping**: it decides pyflakes-on-stderr means `error`, and
that compileall's caret column is unusable so the column is 1. ruff, pyright and
markdownlint are the same deal and are ordinary `findings` producers needing no
new plumbing. The editor's Problems panel is not: Pylance chose the rule, the
position and the severity, and `vscode-extension/src/diagnostics.ts` protects one
law — *"Python owns rules, positions and severity"* — that routing it through
`findings` would break with the feature that reuses it.

**Severity policy belongs to the analyzer row, not to the module.** Measured, and
the two rows disagree for good reasons: ruff's `severity` field said `"error"`
for **1,812 rows out of 1,812** on `src/` — including `S110` and `BLE001`, which
this codebase does deliberately — so it carries no information and the Manager
assigns from the rule code. pyright's varies with `typeCheckingMode` and per-rule
configuration, so it is forwarded. A single global policy would have to be wrong
about one of them.

**Never sum two sources.** No public API in `helpers/observations.py` returns a
combined population or count. `merge_rows` returns rows carrying `sources`, never
a number, and each `SourceReport` keeps its own coverage untouched.

**`analyzed_files` is three-valued and `None` for the editor, permanently.**
`vscode.languages.getDiagnostics()` returns resources that *have* diagnostics; it
does not enumerate what was analysed, so a clean file Pylance examined and one it
never opened are indistinguishable. It is never defaulted from
`files_with_diagnostics`. And `diagnosticMode` is the configured **policy**, not
evidence of coverage.

**The data flows one way, and `observations` is absent from
`DIAGNOSTIC_COMMANDS` to keep it that way:**

```
findings ──> DiagnosticCollection ──> observations.json      (no return arrow)
```

`getDiagnostics()` includes the extension's own collection, so a capture
**multiset-subtracts** what `DiagnosticStore` owns. A `Set` difference is wrong
(two identical diagnostics are two diagnostics) and a filter on `source` is wrong
(a real third-party pyflakes extension sets `source: "pyflakes"` too). Both wrong
implementations were planted and confirmed to go red, and they are caught by
*different* tests.

**A tool that is absent, or that ran and failed, is never a pass.** Availability
is four states — `UNCONFIGURED` / `MISSING` / `READY` / `FAILED` — because
`configured != executable != healthy`, and `FAILED` is the one that would
otherwise render as clean.

**Adding an analyzer is a row plus a captured fixture.** Never a parser written
from a remembered format: three facts in
`tests/fixtures/headless_analyzers/README.md` would have been wrong that way —
pyright's coordinates are 0-based, its payload is not an array, and markdownlint
writes its findings to **stderr** while stdout carries only a banner.

**Obtaining an analyzer is a table row too, and it is a SEPARATE module.**
`helpers/install_analyzers.py` describes package managers by their verbs
(`npm install -g {pkg}`, `uv tool install {pkg}`), so a row declares
`installer` + `package` and nothing branches on a vendor name. **ruff is not on
npm** — the package published under that name is an unrelated ES6 coroutine
library, and installing it would put the wrong thing on the machine while every
log line said success. It comes from PyPI via uv, the route PyScope already
uses. A missing package manager **refuses before spawning** and returns the
command to run, because a `WinError 2` names our command line rather than their
missing tool. And a disabled button states its reason — a greyed control with
no explanation is the same defect as a red row with none.

**`analyze` is PURE_READ because of one flag.** Measured: `ruff check .` writes
`.ruff_cache/` into the project; `--no-cache` does not, and pyright and
markdownlint write nothing. Drop the flag and the classification silently becomes
wrong.
### D1e. Moving content moves it across every boundary keyed to its filename

`helpers/instructions_split.py` empties a file, and that is a **population-moving
operation**, not merely a document edit. Measured the day it was first applied to
three unrelated projects — three different silent failures, none of which raised
anything, because the file still existed afterwards:

- a doc-currency guard's **hand-kept covered list** did not include the new file,
  so 17,870 lines of citations left its reach;
- a **whole-file exemption** on the source meant moving content out swept 21 real
  citations for the first time — a good outcome, arrived at by accident — while
  the source's own exemptions became holes;
- **prose citations** in committed source (`see CLAUDE.md`) went stale without
  breaking: 21 such files in one project, 13 in another, 61 in a third.

So the split **reports the population it is about to strand and claims nothing
more.** `textual_mentions` is a textual-occurrence detector, and its docstring
says so, because the next caller will otherwise read it as a dependency graph:
`see X`, `# X` and `path = "X"` are identical to it and only the last is
load-bearing. It never blocks Apply — a mention is a fact about the repository,
not a fault.

Three rules make the number worth printing, each paid for:

- **A path token, not a substring.** `CLAUDE.md.bak` and `MY_CLAUDE.md` are other
  files. (Honest: across the three projects the token rule and a substring search
  agreed exactly. Insurance, not a measured win.)
- **Sort before you cap.** Filesystem order is not stable, so a byte cap over an
  unsorted walk reports 22 files today and 19 tomorrow with no change. The sort
  cannot be guarded through a real filesystem — small directories already come
  back in name order — which is why `read_repo_text` takes a `_walk` seam.
- **A partial scan is structurally partial.** Capped, unreadable and oversize are
  three distinct facts and none of them is "no mention". They are fields, so a
  caller cannot print a total while holding evidence it is a floor.

`instructions_split` must not import `install_identity` or read `install_dir`.
That is a guard test, not a preference: the scan stays useful for a project whose
Manager lives anywhere.

### D1f. Install identity and fleet ownership are two questions

`helpers/install_identity.py`. They stop being the same question the moment a
second installation exists, which is a **live condition** here: a source
checkout and a `dist/` build, whose `templates/project-baseline.md` differed by
four months. Whichever ran last owns the fleet.

- **Where am I?** `FIRST_RUN` / `SAME` / `MOVED`, from the recorded
  `install_dir` against `_BASE_DIR`. **No record is not a move** — conflating
  them makes every first run after an upgrade announce a relocation and offer to
  rewrite the fleet.
- **Who owns the fleet?** `OWNED_HERE` / `OWNED_ELSEWHERE` / `SPLIT` /
  `UNOWNED`, derived from the PROJECTS. Computed **only over projects that reach
  a baseline** — `reached_baseline == ""` is the measured predicate for "does
  not", and non-resolving projects are reported separately and never move the
  verdict.

**A state never encodes an action.** `SAME` + `OWNED_ELSEWHERE` means *another
install owns these* and nothing more; this cannot tell a deliberate handover
from a second install quietly taking them, so taking ownership stays an
operation somebody invokes. `SPLIT` is first-class and carries per-owner
canonical paths and counts — a bare label would be the population failure again,
and two spellings of one directory are not a split.

**Relocatable keys are an explicit allowlist**, and working it through leaves
`("template_dir",)`. The shortness is the finding. The test is **allowlist AND
contained-in-the-old-install**: `search_roots` is why a computed containment rule
alone is not enough, because a search root *can* live inside the Manager's folder
and rewriting it would silently repoint project discovery.

**Bulk repair refuses a partial fleet** — `SPLIT`, `UNOWNED`, or any
non-resolving project. Otherwise "one action" becomes "one action that silently
fixed half of it", which is the reason `SPLIT` exists.

**Baseline comparison is evidence, not versioning.** Path, size, mtime AND a
content hash, because two different baselines must not look equivalent to
somebody reading only a date and a byte count. No automatic version order is
invented; the user ticks.

### D1g. Help is the repository's markdown, and the key lives in the document

`helpers/help_docs.py` + `helpers/markdown_tk.py` + `controllers/help_tab.py`.
Paid for by a measurement: the hand-written Python help covered **9 of 19**
features while `README.md` already covered **12 of 14** of the ones it missed.
The documentation was better than the help and simply was not the help.

- **A topic is an `<!-- help:key -->` anchor above a heading**, never a registry
  in Python mapping a key to heading text. A registry breaks silently the first
  time somebody rewords a heading, which is the edit a documentation sweep
  makes. **Do not delete these anchors** — they render as nothing on GitHub
  and each one is a page of the application.
- **Python owns WHICH documents are help; markdown owns WHAT TOPICS exist.**
  `HELP_DOCUMENTS` is a list of files, which has no silent-staleness mode; a
  list of headings does. ARCHITECTURE / ROADMAP / VERIFICATION / CHANGELOG are
  excluded on purpose — written for people working ON the Manager, and they
  would bury the documents that answer a user's question.
- **A missing document is a reported `Problem`, never a shorter list.** D1b in a
  new place: a reader cannot tell "nothing to say" from "failed to load".
- **`markdown_tk` is a SUBSET, not a markdown implementation**, and unsupported
  syntax is asserted to render literally. Without those tests it is one "just
  add links" away from a parser nobody trusts.
- **A checkout reads the disk; a build reads a bundle compiled into the exe, and never the disk.**
  `build.ps1` generates `src/_help_bundle.py` from `HELP_DOCUMENTS` (`scripts/build_help_bundle.py`,
  gitignored, removed in a `finally`) and compiles it into the GUI only, so a release's help is
  read-only and cannot drift from the build. There is no fallback in either direction: a stray
  bundle in a checkout is ignored, and a build whose bundle is missing, damaged or short reports a
  `Problem` per document instead of a shorter list. The digest detects accidental damage only; it
  rides inside the same unsigned exe. `dist\docs\` is a human copy the app does not read. The corpus is also compiled to ONE
  self-contained HTML page (`helpers/markdown_html.py`: no script, no resource, escaped text, a CSP
  meta) that rides in the same bundle with its own digest and ships as `docs\help.html`; in a build the
  Help tab's *Open* button opens a read-only temporary copy of THAT page at the topic, in the browser,
  with `{{placeholders}}` filled by HTML-escaped values, and falls back to a read-only copy of the
  bundle's markdown. A build never compiles a page; a checkout opens the real file. A link into the help
  that points at nothing stops the build, and a test holds the page and the Tk pane to the same words. Frozen
  smoke requires a `help_corpus` expectation, so a build that left the bundle out fails.
- **The build must still ship every corpus document**, now as the human copy. `build.ps1` keeps an
  explicit list — a recursive `docs\` copy would ship dev notes to users — and
  `tests/test_build_ships_help_corpus.py` parses it so the list maintains itself. The generator
  also fails the build on a document that is missing, empty or not UTF-8.

### D1h. Lessons are delivered, not indexed

`helpers/lessons_delivery.py`. Paid for by a measurement: every wired project
carried a baseline whose index said "read `gotchas/x.md`", and only the Manager
had those files (Fortuna Lab: a `project-baseline.md` and no gotchas at all).

- **An index is a promise about files.** The baseline names `docs/gotchas/*`, so
  the same operation that writes the baseline must be able to write them, and a
  test compares what the index names with what is delivered, both ways.
- **The corpus is an explicit inventory (`LESSONS`), not a glob.** A file added
  to `templates/gotchas/` changes what every project receives only by editing the
  list, and a test fails until somebody does.
- **Per artifact, never a transaction.** Ten lessons are ten judgments. One edited
  or unreadable file is reported and the rest still arrive; nothing is deleted.
- **Lesson status is its own fact.** It never changes `reach` or `delivery`: a
  stale gotcha does not make a resolving chain read as stale (D1c).
- **A lesson follows its referrer into git.** Gotchas are referred to by
  `project-baseline.md`, so `ignore_alignment` gives them that file's visibility.
  A new Manager-written file that is not registered as a companion is the KicomAI
  defect again.
- **Skipped means skipped whole.** An excluded project gets neither the baseline
  nor the lessons; otherwise it would hold an index pointing at withheld files.
- **Lifecycles differ, on purpose.** The baseline is compiled and synced; the
  gotchas are synced to the existing fleet.

### D1h2. A release is two clicks; the Manager never publishes, and unknown is never a pass

`helpers/release_run.py`, `release_bump.py`, `release_flow.py`, `release_postcheck.py`,
`dialogs/release_run_dialog.py`. For a project whose `release.yml` drafts from a tag.
The first version only printed tag commands and left the version bump, changelog, pull
request and merge to the person; they found it useless on its first real release.

- **The approval covers one merge and one tag.** `Shipper` refuses without it, merges only
  the approved commit (`--match-head-commit`), and pushes only that release's tag. No publish,
  force or remote delete exists. This is the Manager acting on a click; agents still never push tags.
- **The person's folder does not matter.** Files are prepared in a temporary checkout of
  origin's default branch, and project settings are read from THAT checkout, not theirs.
- **Every step is idempotent**, so Continue resumes after a failure or a restart.
- **Checks that could not be read, or never appeared, stop the run.**
- **The project's own scripts are the authority** on version and changelog rules.

### D1i. A Manager commit stages only what it can PROVE is its own

`helpers/manager_changes.py`, `helpers/batch_commit.py`. Paid for by the shape of
the request (one popup per project after a bulk Repair) and by what a convenient
answer would do to a working tree.

- **Three questions, kept apart.** *Which paths might be ours?* is the
  operation's report, and is only where to look. *Is each exactly our change,
  now?* is ownership. *What did we commit?* is read back from git afterwards.
- **A name proves nothing.** `.gitignore` and `CLAUDE.md` match a Manager
  pattern and may also hold a person's edit. Ownership comes from evidence
  recorded around the write (`OperationEvidence`: what was dirty before, the hash
  of what was written): eligible only if clean before, unchanged since, and
  different from HEAD. Anything mixed is excluded whole; there is no partial-file
  staging.
- **The inspection a person saw is not an authorization.** Re-inspect
  immediately before committing, and build the message from the files that
  survive, so a count describes the real commit.
- **Never consume the user's index.** `git add -- <proven files>`, then a
  pathspec commit; never `git reset` first. A failed commit resets only the
  paths this batch added. A file already staged before we began is never eligible.
- **Messages are data.** Exact fixtures per combination, an approved verb, at
  most 72 characters, no decision tree in `compose`. Same eligible set, same
  message; a person's edit is kept as theirs.
- **Side effects follow success per project.** The private-repo sync runs after
  that project's verified commit, never after a failure and never as a batch tail.

### D2. Agent CLIs: a new agent is a table row, never a new literal

`helpers/agent_cli.py` holds one capability table. Adding Codex, Gemini CLI or
anything else means **adding a row**, not adding an `if agent == ...` branch or a
sibling config key at a dozen call sites. That is the rule the whole extraction
exists to preserve, and it is easy to break by accident.

- Spec fields describe **capabilities**, not vendors: `system_prompt_mode`,
  `prompt_transport`, `print_args`. A field named `is_cursor` re-creates the
  cascade the table replaced.
- The persisted backend values still spell the CLI option `"claude_cli"`. It now
  resolves through `cfg.agent_cli`. **Do not rewrite user config to "fix" this** —
  the compatibility guarantee is locked by `tests/test_backend_compat.py`.
- `resolve_agent_cli()` returns three states (`ok` / `unavailable` /
  `unknown_agent`). Never collapse the last two: one means "install it", the
  other means "you have a typo", and an unknown id must never silently run the
  default agent.
- An `argv`-transport agent's prompt is size-checked against the runner's budget
  before spawning. Never truncate to fit.
- Claude Skills (`controllers/snippets.py`) stay pinned to Claude. That is a
  capability difference, not an oversight.

### E. When in doubt, surface, don't decide

- Adding a new top-level dependency? Ask first — the project deliberately avoids LangChain/LlamaIndex per `docs/ROADMAP.md` rule 2.
- About to add a feature flag, backwards-compat shim, or `try/except` swallow? Ask — the user prefers direct changes (see global CLAUDE.md "Don't add error handling, fallbacks, or validation for scenarios that can't happen").
- **If implementing the request cleanly would violate project rules or require disproportionate complexity, explain the tension before coding.** Don't silently bend the rules; don't silently fan-out into a sweeping refactor. Architectural tension is output-worthy.

### F. Refactor budget (prevent thrash)

**Operational form** (easier for the model to obey than %-of-lines): do not modify files outside the direct scope of the request unless (a) needed for compilation/runtime correctness, OR (b) explicitly approved by the user. "I'm changing function X, so I'll also clean up function Y in a different file" → list it at the end, don't bundle it.

- Soft guideline for in-scope cleanup: ~15–20% of touched lines is a reasonable cap on collateral edits within files you're already changing.
- A bug fix or small feature should NOT trigger an 11-file cleanup. Spotted cleanup opportunities go at the end of the response (or use the spawn-task chip) — never bundled into the same diff.
- Cap extractions to ONE per feature commit unless the user asks for a sweep. The Round 4 / Round 5 audits were explicitly user-initiated multi-file campaigns; ordinary day-to-day work is not.

### G. Metric hierarchy (when rules conflict)

Priority order — higher wins:
1. **Correctness** — never break behaviour to satisfy a metric.
2. **Readability** — a coherent 220-line `_build_ui` beats four fragmented 60-line `_build_*_chunk` helpers split on geometry.
3. **Architectural clarity** — semantic grouping, callback injection, no upward imports.
4. **Metric compliance** — line caps, method counts, complexity scores.

If a refactor would improve metric (4) at the cost of (2) or (3), don't do it. Metrics exist to **surface candidates for human judgment**, not to be the goal themselves.

### H. Governance hygiene (meta-rule)

- **New rules require evidence.** Don't add governance rules speculatively. Every rule above traces back to a real recurring failure mode. If a future Claude session goes wrong in a new way, then — and only then — propose a new rule.
- **The caps and rules in this file are the canonical source**, and `helpers/doctor_rules` implements them — it is what the gate runs, so it wins on a disagreement. **`tokensave_complexity` is NOT the same measurement** and must not be used to judge these caps: its headline `score` is `lines + fan_out*3 + fan_in`, and its `cyclomatic_complexity` field is `branches + 1`, which does not count the short-circuits the semantics above do. Measured on `compute_split`: 28 here, 21 there. Both are right about their own definition. Do not silently invent additional thresholds.

---

## Project Overview

**Name:** TokenSave Manager
**Stack:** Python 3, tkinter/ttk (GUI), subprocess (tokensave CLI), threading, pystray (tray icon), Pillow
**Entry point:** `Launch TokenSave Manager.bat` → reads `python_exe` from `manager-config.json` → `src/app.py`
**Purpose:** Windows GUI for managing tokensave MCP project integrations — switching active projects for Claude Desktop, syncing indexes, scaffolding new projects with Claude instruction templates and/or Nuitka build pipelines, and managing search roots via a Settings dialog.

**Current source location:** `D:\Claude Co worker\Token Save Manager Source\`
**Runtime dependency:** `tokensave.exe` — path stored in `manager-config.json` (not bundled with source)

---

## Project Structure

The complete tree -- every module in `src/helpers/`, `src/dialogs/` and
`src/controllers/` with its role -- is **`docs/ARCHITECTURE.md`, section
`## Repository Layout`**, which is read on demand rather than loaded on every
message.

Measured 2026-09-11: ARCHITECTURE names **178 of 187** modules. The copy that
used to sit here named **66**, and cost **16,722 B on every message** to do it.
A hand-kept list only grows by hand, which is the failure mode recorded in
`templates/gotchas/moving-content-moves-its-guards.md`.

The shape, which does not drift:

```
src/
  app.py         App(tk.Tk) + main(). Owns the single ManagerConfig.
  state.py       ManagerConfig -- read-only properties; mutate via
                 raw.update() + save() + refresh_derived().
  constants.py   Palette, regex tables, CREATE_NO_WINDOW, _BASE_DIR, paths.
  helpers/       Pure / IO. Never imports from controllers/ or dialogs/.
  dialogs/       One tk.Toplevel per file.
  controllers/   One tab or command cluster per file.
templates/       project-baseline.md (@included by every wired project),
                 claude-md-template.md, gotchas/, nuitka-build.*
docs/            ARCHITECTURE.md indexes the rest.
dist/            Build output -- see Build Pipeline below.
```

---

## manager-config.json

All machine-specific values. Edit via the Settings dialog in the GUI, or directly in JSON.
Must be updated when the project moves to a new location or machine.

| Key | Purpose |
|-----|---------|
| `tokensave_exe` | Absolute path to `tokensave.exe` (third-party binary, not in this repo) |
| `template_dir` | Absolute path to the `templates/` directory (blank = auto-detect as `<exe-dir>\templates\`) |
| `editor_cmd` | Command (+ optional flags) for Open in Editor, e.g. `code` or `code --new-window` |
| `python_exe` | Path to `pythonw.exe` — used by the `.bat` launcher only; not shown in Settings UI |
| `git_exe` | Optional absolute path to `git.exe`. Blank = auto-detect via `shutil.which("git")` + common Windows install paths. Used by every git subprocess call. Configurable via Settings → Git exe row. |
| `search_roots` | List of `str \| {"path": str, "label": str}` — scanned for tokensave projects. Bare strings are backward-compatible (`label` defaults to `basename`). Each root's label becomes its category header in the Treeview. |
| `project_categories` | Dict `{path: {"category": str, "subcategory"?: str}}` — per-project category override. Set via right-click → 📁 Assign Category…; persisted here automatically. |
| `user_snippets` | List of `{"title": str, "text": str}` dicts — user-defined Claude prompt snippets |
| `auto_commit_after_sync` | Boolean (default `false`) — if `true`, auto-runs `git add -A + git commit` after every successful `tokensave sync`. If the previous commit was `"chore: tokensave sync"`, the new auto-commit is amended onto it. |
| `commit_message_llm` | Dict. AI-commit + general LLM settings. Keys include `enabled`, `provider`, `model`, `api_key_env`, `base_url`, `min_diff_lines`, `max_diff_chars`, `timeout_seconds`, `use_for_sync_autocommit`, `num_ctx` (Ollama context window, default 32768). Read by both `_call_llm` and `LocalAgent`. |
| `mcp_skip_warnings` | List of absolute paths. MCP config files the user has dismissed warnings about. |
| `tokensave_update_poll_hours` | Float, default 1.0 (min 0.25). GitHub releases poller cadence for tokensave update detection. |
| `builtin_snippet_overrides` | Dict `{title: text}`. Per-prompt overrides for the built-in Claude prompt snippets defined in `src/prompts.py`. Defaults are ROM; this dict is the RAM overlay. Default `{}`. |
| `codegraph_exe` | Optional absolute path to the codegraph CLI. Blank = auto-detect (`.cmd`-first via `shutil.which`, then `%APPDATA%\npm\codegraph.cmd`). Configurable via Settings → CodeGraph section. Empty string when not installed — never the bare command name. |
| `claude_cli_exe` | Optional absolute path to the Claude Code CLI (`claude.cmd` from `npm install -g @anthropic-ai/claude-code`). Blank = auto-detect (`.cmd`-first via `shutil.which`, then `%APPDATA%\npm\claude.cmd`). Used by the Git tab's Draft PR button CLI execution path — spawns a detached terminal (`CREATE_NEW_CONSOLE + cmd.exe /k`) rather than capturing stdout. |
| `agent_cli` | Which coding-agent CLI the manager shells out to: `"claude"` (default) or `"cursor"`. Validated, never coerced — an unrecognised value is a configuration error surfaced to the user, not a silent fallback to the default. Absent means Claude, which is what every pre-Cursor config implicitly said. |
| `agent_overrides` | Optional dict `{feature: agent id \| "inherit"}` choosing a different agent CLI for one job. Features are `helpers/agent_cli.FEATURES`: `commit_message`, `draft_pr`, `review`, `test_generation`, `ask`, `scout`, `integration_audit`. Absent, empty and `"inherit"` all mean the default `agent_cli`. A named agent that is not installed is *unavailable*; it never falls back to the default. An unrecognised id, or a value that is not an object, is a configuration error that names the feature. Resolved through `cfg.resolve_agent_cli(feature)`; a guard test fails any new call site that omits the feature. Not written by Settings unless something differs from the default. |
| `enable_agent_handoff` | Boolean, default `false`, and only a literal `true` enables it. Settings -> AI -> "Shared agent handoff" is the switch (it writes the key only when it is on or was already present, so saving Settings never adds it to an install that never had it); a project then takes part only after Projects tab -> right-click -> AI & docs -> "Enable agent handoff here…" (or `handoff --action rule`). Publishing also mirrors the entry's decisions into tokensave's decision memory (`handoff --action mirror` re-runs it; the ledger stays the record). Lets agents publish decisions, next steps and open questions to a ledger through `manager-cli handoff --action publish`, so a Claude session and a Cursor session on one project can read each other's. In a git repository the ledger is `<git common dir>/tokensave/handoff.jsonl`: inside `.git`, so every worktree of a clone shares it and git cannot track it. Only a folder with no `.git` of its own falls back to `<project>/.tokensave/handoff.jsonl`, and the CLI warns if git would not ignore that one. `--action rule` writes a git-ignored `CLAUDE.local.md` block telling agents the command (it holds this machine's paths, so it is never committed; both Claude and Cursor load it, measured); `--action unrule` removes it. `--action marker` is what the Cursor `sessionEnd` hook calls: it records that a session ended (ids and a transcript PATH, never text), and only for a project that has the rule, so a machine-wide hook cannot write to projects the person did not opt in. Reading, `status` and `clear` work whether or not it is on. |
| `enable_agent_orchestration` | Boolean, default `false`, only a literal `true` enables it (same rule as handoff: this lets an agent EDIT FILES). Settings -> AI -> "Delegated agent tasks" is the switch, written only when on or already present. Gates the Tasks tab's "Agent tasks" view: with it off, no launch path starts an agent (`AgentTasksPanel._start` enforces it, not just the button). Independent of `enable_agent_handoff`. See `docs/ORCHESTRATION.md`. |
| `orchestration_limits` | Optional dict overriding the launch limits (`helpers/orchestration_limits.KEYS`: `max_running_total`, `max_running_per_project`, `max_open_worktrees`, `min_free_bytes`, `wall_clock_seconds`, `max_output_bytes`). A value that is not a whole number >= 1, or an unknown key, is reported and its DEFAULT kept - never read as "unlimited". Default `{}`. |
| `cursor_cli_exe` | Optional absolute path to the Cursor Agent CLI. Blank = auto-detect (`cursor-agent` on PATH, then `~/.local/bin`, where the Windows installer writes it — NOT `~/.cursor/bin`). Empty string when not installed. |
| `cursor_cli_model` | Model passed to manager-spawned Cursor calls. Default `""` (let Cursor choose). Deliberately NOT mirrored from `claude_cli_model`: Anthropic model ids are not valid Cursor model ids. Settings → Paths & Tools has a free-text Model box plus a **Refresh list** button that reads `agent --list-models` (`helpers/cursor_models.py`); the list is fetched only on click and a stored model that is not in it is kept and reported, never replaced. |
| `gitignore_cursor_mcp` | Boolean, default `true`. Adds `.cursor/mcp.json` to a project's .gitignore after binding. Names the FILE, never the `.cursor/` directory — `.cursor/rules/` is shared project config and must stay committed. |
| `pyscope_exe` | Optional absolute path to the PyScope CLI. Blank = auto-detect (`pyscope.exe` then `pyscope` on PATH, then `~/.local/bin`, where `uv tool install` writes its shims). Empty string when not installed — never the bare command name. Non-empty means *configured*, which is not the same as *executable* or *healthy* — see `helpers/pyscope.status`. **Not** a row in `helpers/agent_cli.py`: PyScope is an analysis tool, not a coding-agent CLI. |
| `instructions_skip_paths` | Optional list of absolute project roots the instruction-chain wiring must never write to (upstream clones, vendored checkouts). They are still discovered, classified and **counted** — excluding them from the population would move the denominator silently — but are never offered a fix and are refused by `plan_wiring` itself, not merely by the button. Honoured by an explicit Retrofit too. Default `[]`. |
| `ruff_exe` | Optional absolute path to the ruff binary. Blank = auto-detect (`.exe`-first: it is a native binary, not an npm shim). Empty string when not installed. Read by `helpers/headless_analyzers.ANALYZERS`, which owns probe order per row — there is deliberately no `_detect_ruff` in `helpers/detection.py`, because that would be a second place that knows how to find it. |
| `pyright_exe` | Optional absolute path to pyright. Blank = auto-detect, **`.cmd`-first** (npm shim; the bare name raises WinError 2 from Python). Same table, same rules. |
| `markdownlint_exe` | Optional absolute path to markdownlint. Blank = auto-detect, `.cmd`-first, probing both `markdownlint-cli2` and the older `markdownlint`. |
| `install_dir` | Where this installation was the last time it ran. **Seeded only when absent**, and the ordering is load-bearing: writing it unconditionally on load would erase the evidence of a move before the check could see it. Empty means no record, which is **not** evidence of a move. Compared against `constants._BASE_DIR` via `instructions_posture.canonical` — lexical, so an install reached through a junction reads as a different install. |
| `tokensave_last_seen_version` | The last tokensave version the Manager observed on disk, without a `v` prefix. **Seeded only when absent**; a malformed value is left exactly as found (reseeding would erase the evidence) and the Upgrade span then reads UNKNOWN. Written by `helpers/tokensave_versions.observe`, on the Tk main thread only — `cfg.save()` is an unsynchronised dump. |
| `tokensave_version_transition` | `{"from", "to", "observed_at"}` — the latest observed UPWARD change in the installed version. A *transition*, not an "upgrade": the Manager saw two versions, not who replaced the binary, and `observed_at` is when it noticed. Read by `check_tokensave_integration.py` to build the Upgrade span; `--from` overrides it for one report and is never stored. |
| `known_projects` | Dict `{normalized path: {path, name, root, root_label}}`, written by `helpers/missing_projects.remember` on every refresh. Lets the Projects tab show a "⚠ Not found" group for a project that left every search root. Never pruned automatically (an unplugged drive must not erase it); only right-click → Forget removes an entry. |
| `doctor_skip_monolith_paths` | Optional list of project-relative paths Doctor's monolith audit should skip (e.g. `["src/tokensave-wrapper.py"]` for intentionally single-file modules). Default `[]`. |

---

## Documentation & Key Files

| File | Role |
|------|------|
| `src/app.py` | Entry point — `App(tk.Tk)` + `main()`. Constructs the single `ManagerConfig` instance and the tab controllers. |
| `src/state.py` | `ManagerConfig` dataclass — runtime-mutable settings with read-only `@property` getters. Mutation: `cfg.raw.update(...) + cfg.save() + cfg.refresh_derived()`. |
| `src/controllers/` | Tab + sub-controllers — see `docs/ARCHITECTURE.md`. Each takes only the callbacks it needs (callback injection, never parent reference). |
| `src/dialogs/` | One `tk.Toplevel` per file. See `docs/ARCHITECTURE.md`. |
| `src/helpers/` | Pure / IO helpers (git, llm, mcp, commit_messages, release, etc.). No UI dependencies — safe to import from anywhere. |
| `src/tokensave-wrapper.py` | MCP server wrapper for Claude Desktop — reads same `manager-config.json`. **MUST stay single-threaded AND pass `sys.stdin/stdout/stderr` to `Popen` explicitly** — read `docs/MCP_INTEGRATION_GOTCHAS.md` before touching. |
| `manager-config.json` | Single source of truth for all machine-specific paths |
| `templates/project-baseline.md` | @included by every retrofitted project's CLAUDE.md — edit here to update all |
| `templates/claude-md-template.md` | Reference text for recognising an untouched `BASIC_INSTRUCTIONS.md`; no longer written into projects |
| `build.ps1` / `build.bat` | Nuitka build pipeline — compiles to standalone `.exe` files in `dist\` |
| `Launch TokenSave Manager.bat` | Reads `python_exe` from `manager-config.json` via PowerShell, launches manager |
| `docs/ARCHITECTURE.md` | Class structure, UI layout, data flow, threading model, config system |
| `docs/ARCHITECTURE_TOKENSAVE.md` | How tokensave.exe works internally |
| `docs/UPGRADE_INTEGRATION.md` | Tokensave upgrade workflow — run after each new tokensave release |
| `docs/GITHUB_GUIDE.md` | Beginner GitHub guide — shipped in `dist\docs\` |
| `docs/ROADMAP.md` | Staged plan for local AI features |
| `docs/MCP_INTEGRATION_GOTCHAS.md` | Postmortem field manual — **READ before changing the wrapper** |
| `docs/RELOCATING.md` | What moving this installation breaks, and the one button that repairs it |
| `docs/AGENT_ARCHITECTURE.md` | LocalAgent + tool registry + the locked propose-only rules |
| `docs/VERIFICATION.md` | How a live UI check is made to measure something rather than look green |
| `docs/*.md` | Further references (agent backends, PyScope, Windows findings, `upstream-issues/`). `ls docs/` — ARCHITECTURE.md documents each; this table is deliberately not a second enumeration |
| `CHANGELOG.md` | Feature history |

---

## Build Pipeline (build.ps1 / build.bat)

Produces two standalone `.exe` files in `dist\` with no Python install required.
Run by double-clicking `build.bat`.

```
dist\
  tokensave-manager.exe         — main GUI
  tokensave-wrapper.exe         — MCP wrapper for Claude Desktop
  manager-config.json           — clean (user configures on first run)
  manager-config.example.json   — annotated template
  TOKENSAVE_GUIDE.md
  CHANGELOG.md
  templates\                    — all template files copied here
  docs\                         — GITHUB_GUIDE.md, ARCHITECTURE.md, ARCHITECTURE_TOKENSAVE.md
```

Key Nuitka flags:
- `--onefile` — single portable executable per script
- `--windows-console-mode=disable` — no console window for GUI builds
- `--enable-plugin=tk-inter` — bundles TCL/TK DLLs (critical; silent crash without it)
- `--include-package=PIL,pystray` — bundle GUI/tray dependencies recursively
- `--remove-output` — cleans temp `.build`/`.dist` dirs after packing
- `--assume-yes-for-downloads` — auto-accepts MinGW download if MSVC absent
- `--windows-icon-from-ico` — optional; place `icon.ico` in project root

`build.ps1` runs `Clear-NuitkaOrphans` before and after each compile to remove leftover `*.onefile-build` / `*.build` dirs that AV file locks may have prevented cleanup of.

Prerequisites: `pip install nuitka ordered-set zstandard pillow pystray`

See `templates/NUITKA_GOTCHAS.md` for known pitfalls (BOM in config, cp1252 subprocess crash, etc.).

---

## Project-Specific Rules

Rules are grouped by subsystem. The top **Working Rules** section governs *how* to make changes; this section governs the *invariants* the code already obeys.

### Config & State

- **Where `manager-config.json` lives is `config_home`'s decision, not a path to build by hand.** A packaged Manager keeps it, and its logs, in `%LOCALAPPDATA%\TokenSaveManager\`; a source checkout keeps it in the repository root, unchanged. `TOKENSAVE_MANAGER_CONFIG` (one explicit file) and `TOKENSAVE_MANAGER_HOME` (another home folder) override, in that order, and both make a driven run isolated. The first packaged start with nothing in the home COPIES the old config (beside the exe, then the newest sibling release folder) after checking it parses, verifies the copy by hash, never overwrites, never deletes the original, and records it in `config-migration.json`. Only the Manager (`ManagerConfig.load`) migrates; the CLI and the wrapper read through `config_home.read_path` and write nothing. Never ship a `manager-config.json` in a release (the zip check refuses one: a clean config beside the exe overwrote real settings on an unzip-over). Read the path from `constants._CONFIG_PATH`; do not join `_BASE_DIR` and the file name.
- **`manager-config.json` is the only file with absolute paths.** All other path logic derives from `__file__` or reads from config. Never hardcode paths back into `src/app.py`, `src/state.py`, or `src/tokensave-wrapper.py`.
- **`template_dir` is the source of truth** for template paths. `basic_instructions_template` and `baseline_include_line` are derived from it automatically via `cfg.refresh_derived()`.
- **`project-baseline.md` is shared across all retrofitted projects.** Changes propagate immediately to every project that has been retrofitted — edit carefully.
- **`search_roots` dual format** — `_root_path(r)` and `_root_label(r)` are the only places that should read a root entry. Never access `r["path"]` or `r` directly elsewhere; bare strings and dicts must both be handled transparently.
- **`project_categories` is the sole source of truth** for per-project category overrides. `refresh()` reads it directly from `cfg` — no in-memory cache. `_do_assign_category()` always calls `cfg.save()` after mutating it.
- **Settings dialog opens automatically on startup** if `tokensave_exe` or `template_dir` are missing or invalid — this is the intended first-run experience on a new machine.
- **`_active_snippets_map`** is the single source of truth for listbox index → snippet data. Never do raw index arithmetic against `PROMPT_SNIPPETS` length — always consult the map. The separator entry has `type == "separator"` and must be skipped in all action handlers.

### Subprocess

- **`CREATE_NO_WINDOW`** must be passed to every `subprocess.Popen` call to suppress Windows console popups.
- **`.bat` build scripts MUST be invoked via `cmd.exe /c <name>`** — passing the bare `.bat` to `subprocess.Popen` raises `WinError 193: %1 is not a valid Win32 application` on Windows because `.bat` files aren't executables. `.ps1` files use `powershell -ExecutionPolicy Bypass -File <name>`.
- **`_GIT_ENV_NO_PROMPT`** must be passed as `env=` to `_shell_capture()` for all network git commands (push, pull). It sets `GIT_TERMINAL_PROMPT=0`, preventing an infinite hang when credentials aren't cached. Compatible with Git Credential Manager (GCM authenticates via browser, not stdin).
- **Windows `.cmd` resolution priority** — `_detect_npm()`, `_detect_codegraph()`, `_detect_claude_cli()` all probe `.cmd` BEFORE the bare name (`shutil.which("name.cmd")` first, then `shutil.which("name")`). This is critical because npm-installed CLIs on Windows are `.cmd` shims, not `.exe` files; `subprocess.run([list, ...])` with a bare `.cmd` raises `FileNotFoundError` unless the full filename including extension is passed.
- **`cmd.exe` multi-quote parsing**: when both an exe path and an argument contain spaces, `cmd.exe` strips the outermost quotes. The fix used in `helpers/claude_cli.py` is the `""outer""` double-double-quote wrapper passed as a raw string with `CREATE_NEW_CONSOLE`, never as a list. See the helper's docstring before adding similar patterns.
- **`_shell_quote_win(path)`** (in `helpers/scaffold.py`) wraps a path in double-quotes if it contains spaces, escaping any embedded `"`. Use it for every path embedded in a **cmd-compatible hook command string** (the `"command"` value in `.claude/settings.json` hook JSON). NOT for PowerShell, bare subprocess lists, or contexts with variable expansion. It is the only correct quoting path for hook JSON — do not inline equivalent logic elsewhere.

### Driving the app for a live check — do NOT use the mouse

Some findings only exist in the running window, so live checks are routine. **Do
not drive them through the machine's input queue.** `SetCursorPos` +
`mouse_event` jumps the cursor, requires the Manager to hold focus for every
step, and makes the screen unusable for the length of a run. It is also fragile
in a way that reads as an app bug — during the Roadmap-11 session a click
intended for the Manager landed in a browser and started its dictation
recorder, and `SetForegroundWindow` was refused by Windows' foreground lock
anyway.

**Script the app from inside instead.** `TOKENSAVE_MANAGER_DRIVE` names a JSON
file of steps (`src/debug_drive.py` documents the shape), run on Tk's own timer
inside the process:

```bash
TOKENSAVE_MANAGER_DRIVE=/path/to/script.json python src/app.py
```

    {"do": "tab",    "name": "Projects"}     matches on containment, so no glyph
    {"do": "dialog", "name": "mcp"}          also "settings"; grab is released
    {"do": "click",  "text": "show"}         Button.invoke() — no cursor
    {"do": "select", "project": "D:/x"}      Projects-tab row, by path
    {"do": "doctor", "project": "D:/x"}      the REAL Doctor, waited on
    {"do": "report", "what": "log", "from": "Extra checkouts"}   OUTPUT pane
    {"do": "scroll", "to": "bottom"}
    {"do": "report", "what": "mcp"}          per-row state + badge + issue
    {"do": "shot",   "path": "C:/tmp/x.png"}
    {"do": "wait"} {"do": "quit"}

`after_ms` on any step is how long to wait BEFORE the next one, which is how a
background check is waited on (default 400 ms). Give `shot` an **absolute**
path outside the repo.

**`shot` is a `PrintWindow` render, not a screen grab** (`helpers/window_capture.py`),
so the window can sit behind whatever you are working in, or be driven with
nothing on screen. PNG is encoded longhand with `zlib` — Pillow would be this
project's first runtime dependency and the import guard would reject it.

**Prefer `report` over `shot`.** A screenshot has to be looked at; a report of
what each row actually says can be diffed, pasted and asserted on. For "is this
row claiming something it cannot know", the label text *is* the finding — that
is how the ten false-green MCP rows were confirmed.

Two traps, both already paid for: a `click` whose command re-renders the pane
**destroys the button**, so read its label before `invoke()`; and `_say()`
exists because every badge here is `✓`/`⚠`/`✗` and a cp1252 console raises
`UnicodeEncodeError` inside the step handler, which stops the timer chain and
looks exactly like the app hanging.

**A drive cannot start while a real Manager is open, so run it isolated.** The
single-instance mutex makes a second launch raise the user's window and exit
(hidden to the tray counts as open), and closing the user's instance is not an
option: it may hold unsaved Settings or an operation in flight. Use the launcher:

```bash
python scripts/drive/run_isolated.py scripts/drive/geometry-sweep.json
```

It copies the real `manager-config.json` into a scratch folder, points
`TOKENSAVE_MANAGER_CONFIG` at the copy and starts the app with the drive. **The
lock is skipped only when isolation is proven** (`helpers/isolated_run.py`): the
drive variable set AND a config override that is not the install's own file.
Either alone changes nothing, because two processes saving one config is
last-writer-wins. An isolated run also leaves out the extension-request poller
(both instances would answer one request), the tray and the update poller, keeps
its logs beside the scratch config, and titles its window `TokenSave Manager
[drive]` so nothing that looks for "the Manager" can pick it. It never creates
the mutex, so `manager_running()` still describes the real Manager.

What it does not isolate: a drive step that writes a PROJECT (wire, sync, commit)
writes the real repository. Report and screenshot steps are the safe ones.

The same pattern lives in Fortuna Lab (`FORTUNA_DRIVE`) and OpenChem Studio
(`OPENCHEM_DRIVE`); this is the Tk port of it.

### GUI / Tkinter

- **All tkinter widget updates from background threads must go through `self.after(0, ...)`** with a `winfo_exists()` guard. Direct widget calls from threads will crash. Background-built widgets must be constructed on the main thread via `after(0, ...)` — never inside the worker.
- **`messagebox.askyesno` must run on the main thread** — in `cmd_git_init`, the "Create initial commit?" prompt is scheduled via `self.after(0, ask_initial_commit)` from the background thread.
- **Catppuccin palette key is `subtext`, NOT `subtext0`.** The only subtext shade defined in `C` is `subtext` (#bac2de). Using `C["subtext0"]` raises `KeyError` and silently aborts the current widget build.
- **Settings content packs onto its PAGE BODY, never on the tab.** Settings is a tab (`controllers/settings_tab.py`) with five pages, each its own `Canvas + body Frame` scroller. A section receives that `body` and packs everything onto it. The tab frame's only direct children are the startup-note label, the dirty bar and the inner Notebook — a section packed onto the tab instead would render almost right and then outlive its page, which `tests/test_settings_tab.py` guards. Mousewheel is bound on both the canvas and the body per page; a nested scrollable sub-widget must intercept the wheel event so it doesn't double-scroll.
- **A Settings section receives its host; it never discovers one.** The contract is `dialogs/settings_section.py`: `__init__(host, body, cfg, **injected)`, `save_into(raw) -> bool`, `bind_dirty(callback)`, and an optional `snapshot()` for state outside Tk variables. `host` is the application window, for `after()` / `parent=` / child-Toplevel parenting only. **No `.master`, `.winfo_toplevel()` or `.nametowidget()`** — `PathsSection` used to read the App as `self._dlg.master`, which inside a Notebook page silently resolves to the Notebook, so a `getattr(..., None)` returned None permanently while the buttons raised. Guarded by an AST test, on the rule rather than on one spelling.
- **Settings Save is a staged transaction.** Sections write into a `copy.deepcopy` of `cfg.raw`; a section returning False aborts with the live config untouched; the commit is `raw.clear(); raw.update(staged)` so the dict's IDENTITY survives. `dict(cfg.raw)` is not enough — `AISection.save_into` mutates the nested `commit_message_llm` in place and a shallow copy writes straight through. Filesystem side effects (the pre-commit hook) run after the commit and never roll it back.
- **`_Tooltip(widget, text)`** is the hover-tooltip helper. 650 ms delay before showing, auto-destroyed on `<Leave>` or `<ButtonPress>`. Add tooltips to any new button targeting beginner users.
- **Treeview iids**: Category/sub-category rows use `iid="cat:<name>"` / `iid="sub:<cat>:<sub>"`. Project rows use `iid="proj:<path>"`. `_selected_path()` and `_on_right_click()` both guard by checking `iid.startswith("proj:")` — never assume the selected row is a project row.
- **`except as e` deferred-lambda NameError**: Python clears the exception variable at the end of the `except` block, so `except Exception as e: ... after(0, lambda: messagebox.showerror("...", str(e)))` will NameError when the lambda fires. Fix: `err_msg = str(e)` then `lambda m=err_msg:`. Already fixed in `dialogs/settings.py`, `controllers/shadowlinks_ctrl.py` — match this pattern.
- **Late-binding lambda in loops**: when generating rows in a for loop, capture loop variables as default kwargs: `lambda f=filepath, b=btn: handler(f, b)`. Without `f=filepath`, every callback captures the last loop value.
- **`ProposalBridge` threading invariants** (Roadmap-2 P1 — applies to ANY future agent write-tool work that wires through `dialogs/proposal.py:ProposalBridge`): (1) `event.wait()` only ever runs on the agent worker thread — NEVER the Tk main thread. (2) Dialog construction and destruction always happen on Tk main via `root.after(0, ...)`. (3) `_resolve()` is idempotent under a `threading.Lock` — first resolution wins; late clicks after timeout, double-callbacks, and external cancellation all reduce to no-ops. (4) Disk I/O happens on the agent worker thread (in `post_accept`), not Tk main, so AV / OneDrive / Defender stalls can't hitch the GUI. (5) Each agent run gets its OWN bridge instance — never share, or an abandoned proposal can starve concurrent runs. (6) `AskTabController` and `AITasksController` each register active bridges in a Lock-guarded set; `App._quit_app` calls `cancel_all_proposals()` on both before destroy so worker threads never deadlock on a destroyed Tk event loop.
- **`AITasksController` is the home for all long-running AI write tasks** (Roadmap-3). It orchestrates tasks only — shared infra (LLM calls, ProposalBridge lifecycle, error formatting) belongs in `helpers/`. Per-task per-project locking via `_running: set[tuple[path, task_name]]`; right-click menu builders check `is_running()` before rendering AI menu items. New AI write features go here, NOT into existing deterministic controllers like `git_ops_ctrl.py` or `git_tab.py`.
- **Window geometry save/restore** (Roadmap-4): Before `withdraw()`, save `self.geometry()` to `self._last_geometry` AND persist it to `cfg.raw["window_geometry"]` + `cfg.save()`. In `deiconify()`, apply `self.geometry(self._last_geometry)` first. On startup, read `cfg.raw["window_geometry"]` and call `_geometry_on_screen(root, geom)` before applying — the helper guards against off-screen positions after monitor changes. Minimize to taskbar (`_`) must NOT call `withdraw()`; only the X button (WM_DELETE_WINDOW) should hide to tray.
- **Right-click menu `…` discipline**: Append `…` to any `Menu.add_command(label=...)` that opens a dialog requiring further user input before executing (e.g. "Git Commit…", "Settings…"). Commands that execute immediately get NO `…` (e.g. "Sync", "Refresh", "Copy path"). This rule applies to ALL context menus across `src/controllers/`.

### Git Operations

- **Git commands use `git -C <project_path>`** — they operate on the selected project's own repo. No git history is stored in or associated with the manager.
- **`_is_local_git_repo(path)` vs `_is_git_repo(path)`** — `_is_local_git_repo` uses `os.path.exists(.git)` (supports both directories AND worktree pointer files). `_is_git_repo` uses `git rev-parse --git-dir` which walks UPWARD and would falsely identify nested project folders inside an unrelated parent repo. Use `_is_local_git_repo` whenever the intent is "should we treat this folder as its own version-controlled project?". `_offer_commit_after_change` uses the local check.
- **`GIT_EXE` / `cfg.git_exe` is the single source for the git executable path.** All git subprocess calls use `[self._cfg.git_exe, ...]` — never bare `"git"`.
- **`_is_auth_error(text)`** is the single check for GitHub authentication failures. Use it after every push/pull rc != 0 to decide whether to show the GCM setup message vs. a generic error.
- **`_git_show_diff()`** caps rendering at 2000 lines to prevent main-thread stutter on large generated files.
- **`SwitchBranchDialog.pick()`** is a static synchronous picker used by `cmd_git_delete_branch`. It blocks via `parent.wait_window()` and returns the selected branch name or `""`.
- **Git tab state** — `self._git_path` tracks the project currently shown in the Git tab. `_on_project_select()` and `_on_tab_changed()` keep it in sync. Never read `self._git_path` without a `if not self._git_path: return` guard.
- **Git tab layout order** — action buttons are packed **before** the diff viewer in `_build_git_tab()`. The diff viewer has `expand=True` and fills remaining space. Buttons stay visible even when the window is small.
- **`cmd_git_log` does not open a popup.** It switches the notebook to the Git tab and calls `_git_refresh()` so all git information lives in one place.
- **`_git_op_in_flight` + `_git_begin_op()` / `_git_end_op()`** is the locking pattern for Git tab operations. Every new git command method MUST follow this shape: call `_git_begin_op()` synchronously before spawning the worker; the worker's `finally` calls `self.after(0, self._git_end_op)`. Prevents double-click races.
- **`_parse_git_status_v2(text)`** and **`_format_git_status_cell(status, has_git)`** are pure functions. They are the only place that knows about the porcelain v2 format. Status dict shape: `{"dirty": bool, "ahead": int, "behind": int, "has_remote": bool}`.
- **Async Git status column** — `_kick_off_git_status_refresh()` runs status checks in a background thread with `time.sleep(0.05)` yield between projects. Caches the result on the project dict via `_git_idx_mtime` keyed against `.git/index` mtime; unchanged projects skip the subprocess. Only one refresh runs at a time. Never run synchronous status checks in `refresh()` itself.
- **Git tag system: baseline + status override.** Project rows are tagged with one baseline tag (`active`/`git_only`/`scaffold`/`normal`) plus one git-status override tag (`git_clean`/`git_dirty`/`git_ahead`/`git_behind`/`git_mixed`/`git_pending`/`git_none`). Tkinter resolves foreground from the later tag in the tuple. `_GIT_STATUS_TAGS` is the canonical set of override tags — never strip tags by `startswith("git_")` because `git_only` is a baseline tag with a completely different meaning.

### Gitignore

- **`.claude/` MUST be in `.gitignore`.** It holds Claude Code's local per-machine session settings (Stop hooks, transcripts) which should never be committed. `_BASELINE_GITIGNORE` (written by `cmd_git_init`) already includes it.
- **`.pyscope/` is in the baseline for a functional reason, not a tidiness one.** PyScope writes `<project>/.pyscope/` ONLY when git ignores it, and otherwise keeps the project's analysis in per-user app data. Removing the pattern does not merely leak a cache directory into git status — it moves the cache somewhere else.
- **`_BASELINE_GITIGNORE`** is written by `cmd_git_init` when no `.gitignore` exists. Covers Python cache, Nuitka build output, tokensave index, and virtual environments. Always write it *before* any `git add -A` call to avoid committing machine-specific binary files.
- **`_ensure_gitignore(path)`** non-destructively merges `_BASELINE_GITIGNORE` entries into an existing `.gitignore`. Idempotent. NOT exposed as a right-click action anymore — the user-facing entry is `GitignoreDialog`.
- **`GitignoreDialog`** is the user-facing `.gitignore` editor. Opened via right-click → **📋 Manage .gitignore…**. Template buttons are push buttons (not checkboxes) so reopening the dialog doesn't lie about which categories were "applied". Blank lines in `_original_lines` are tracked by index but not rendered — preserved verbatim on save. After Save, calls `_offer_commit_after_change(path, ".gitignore")`. Browse + untracked-files panel (Roadmap-1) add files via `_add_custom`; both go through the cross-drive / parent-traversal guards.
- **`_GITIGNORE_TEMPLATES`** is the single source of truth for category → pattern mappings. The Baseline category is derived from `_BASELINE_GITIGNORE` via `_baseline_patterns()` at module load — never hand-maintain two lists.
- **`_read_gitignore_lines(path)` / `_write_gitignore_lines(path, lines)`** are the pure file-IO helpers. Read uses `utf-8-sig` (BOM-tolerant). Write is atomic via `.tmp` + rename and always ends with a trailing newline. Use these instead of inline `open()` calls.
- **Template injection is action-oriented, not stateful.** Clicking `[+ Python]` appends to `_additions`. Never reintroduce checkbox-style templates: reopening the dialog reads raw lines from the file, not category state, so checkboxes would mislead the user.

### Commit / Release

> **Commit and push policy comes from the Agent Policy, not from this file.** `project-baseline.md` (compiled from Settings → Git & Policy → Agent Policy…) says whether an agent may commit or push; follow it and do not ask for permission it already grants. When commits are allowed, a local `git commit` from the session is fine. The Manager's Git Commit dialog (Ollama-drafted message, pre-commit AI review) is an option the user can choose, not a default to steer them toward. Never force-push, and never push tags or delete remote branches.

- **`_suggest_commit_message(repo_path, status_text)`** is the multi-strategy orchestrator for the Git Commit dialog suggestion. Chain order (highest-quality first): LLM (if enabled) → CHANGELOG.md staged bullets → diff content → file-name patterns. Every non-empty result passes through `_sanitize_commit_message` which enforces 72-char subjects, imperative mood, blocks filename listings, and escalates generic `chore:` to `refactor:` when source files changed. NEVER duplicate any of these helpers.
- **`_pending_diff(repo_path, *paths)` uses `git diff HEAD`, NOT `git diff --cached`.** The Git Commit dialog generates suggestions BEFORE the user stages files — `--cached` would always return empty. Any new helper needing the pre-commit diff MUST use this function.
- **`_call_llm_for_commit_message(cfg, repo_path)` MUST silent-fallback on every failure path.** Supported providers: `anthropic`, `openai`, `openai_compatible`. Any exception, timeout, missing key, empty response, or sub-`min_diff_lines` diff returns `None`. NEVER let an LLM error surface in the commit dialog. Result is always passed through `_sanitize_commit_message`.
- **Auto-commit-after-sync has two modes.** Default: `chore: tokensave sync` with amend-stacking (each new sync amends the previous sync commit). Opt-in: `commit_message_llm.use_for_sync_autocommit = true` — each sync gets a unique AI-generated message and amend-stacking is DISABLED. Mode is decided in the `_run` worker around the `auto_commit_after_sync` block — never branch this logic anywhere else.
- **GitCommitDialog does per-file staging.** Each working-tree entry is rendered as a checkbox row with a colour-coded status badge. The callback signature is `(path, message, selected_files: list[str])`. `_do_git_commit()` runs `git reset` → `git add -- <selected_files>` → `git commit -m <message>` to guarantee only ticked files are committed.
- **Auto-commit after sync** uses `git diff --cached --quiet` (exits 1 when staged changes exist) to guard the `git commit` call — guarantees no empty commits when the working tree was already clean. If the previous commit was `"chore: tokensave sync"`, the commit is **amended** instead of stacking.
- **`_bump_version` accepts four kinds: patch / minor / major / hotfix.** Hotfix is the intentional non-semver one — bumps a 4th segment (`v1.0.4` → `v1.0.4.1`). Patch/minor/major always normalise BACK to 3-part. `_suggest_bump_kind` never returns "hotfix" — it stays a manual user choice.
- **`_classify_commits_for_changelog(commits)` is the canonical commit-prefix → changelog-section mapping.** Used by `ReleaseWizardDialog` to auto-draft release notes. Edit `_TYPE_TO_SECTION` and `_CONVENTIONAL_RE` in lockstep at module scope. The regex is subject-only by design; body text gets a separate `"BREAKING CHANGE:"` substring check.
- **A project whose `.github/workflows/release.yml` drafts from a tag is released by that workflow, not by the Wizard.** `_release_workflow_drafts` (exists, reacts to `tags:`, creates its release with `--draft`) switches the Wizard to `_pub_check_tag` → changelog → commit → tag → push and stops: no build, no zip, no `gh release create`, so one version has one source for its files. `_pub_check_tag` runs the project's `scripts/release_info.py check-tag` BEFORE anything irreversible (the workflow refuses a tag that is not the source's version, but only after the tag is on the remote); a check that could not run fails rather than passes. The CHANGELOG step is required in that mode, because the workflow takes its notes from that section, and notes over GitHub's 125,000-character cap are refused up front (`RELEASE_NOTES_LIMIT`, mirrored by `scripts/release_info.NOTES_LIMIT`): keep the `## [x.y.z]` section a summary and put long detail under a `## [` heading that is not a version, which ends the section. A project without such a workflow keeps the full pipeline below.
- **Release Wizard sequencing — local tag BEFORE push.** Pipeline: build → zip → patch CHANGELOG → stage CHANGELOG and the consumed `changelog.d/` fragments (`git rm`) → commit → local `git tag -a` → `git push --follow-tags` → `gh release create`. Never reorder — the recovery messages baked into `_publish_worker` assume this exact sequence.
- **`constants.APP_VERSION` is the one version number.** `vscode-extension/package.json`, the CHANGELOG section a release's notes come from, the tag and the built executables' version resource all restate it, and `tests/test_release_version_contract.py` holds the first three (a version bump without its `## [x.y.z]` section, or without the extension's `package.json`, fails the suite). The exe resource is checked against the real build by `scripts/frozen_smoke.py`. `scripts/release_info.py` is the reader (`check-tag`, `notes`).
- **A frozen build is judged by running it, layer by layer.** `scripts/frozen_smoke.py --dist <folder>` checks the version resource of all three exes, the CLI from a foreign directory, and the GUI on `scripts/drive/frozen-smoke.json`, in a scratch folder with a scratch config so `dist\` is never written to, and then the same exes CONFIGURED (real tokensave and git, the build's templates, a scratch repo that `tokensave init` indexed). A first-run-only smoke is blind: with nothing configured every tokensave and git field is null, so a `status` envelope passes while saying nothing. A drive `select` or `tab` that matches nothing only prints; assert with `expect` (`project_row` for a listed project). Source tests passing, the frozen GUI starting, the frozen CLI answering and an extracted zip passing are separate claims; do not report one as another. `helpers/frozen_smoke.py` fails closed.
- **The installer is built from the validated zip, and proved by installing a TEST build of it.** `build.ps1 -Release -Installer` (`scripts/make_installer.py`, Inno Setup 6) drives `packaging/tokensave-manager.iss` with `/DTestBuild` (its own AppId and data folder) through install, upgrade and every uninstall option before it compiles the shipped one from the zip's contents, so the installer can never hold a file the zip check refused. `helpers/installer_drive.py` refuses to run if the real AppId is registered. Settings are never in the install folder (`config_home`), so an upgrade deleting `templates/` and `docs/` cannot reach them; keep it that way, and change the script and `tests/test_installer.py` together.
- **Changelog fragments are the release notes when `changelog.d/` exists.** A PR adds `changelog.d/<stamp>-<slug>-<hex>.md` (`python scripts/changelog.py new <slug>`) instead of editing `CHANGELOG.md`, so parallel sessions cannot conflict on it. Fragments hold `### Added|Changed|Fixed|…` sections of `- (area) **Lead.** why` bullets; `check` validates them. The Wizard drafts the notes from them (replacing the commit-derived draft), blocks Publish while any is invalid, and `git rm`s them in the same release-prep commit that writes the `[<version>]` section, so a consumed fragment can never come back. `scripts/changelog.py build` (fold into `[Unreleased]`) is for projects that release some other way. Logic is `helpers/changelog_fragments.py`; do not duplicate it.
- **Release Wizard pre-flight refuses dirty trees.** `cmd_git_release` blocks if `git status --porcelain` shows anything other than `CHANGELOG.md`. Do not relax this check.
- **`_zip_dist` MUST strip trailing `.zip` before calling `shutil.make_archive`.** `make_archive` re-appends the format extension automatically. The helper also uses `root_dir=dist_path, base_dir="."` so the resulting zip is flat. Never call `make_archive` directly elsewhere.
- **`_patch_changelog` is idempotent by design.** First scans for an existing `## [<version>]` header; if found, replaces the block. If absent, inserts below `## [Unreleased]`. If neither exists, returns `(False, "missing anchor")` and writes nothing. Atomic write via `.tmp` + `os.replace`. Replacement boundary: only up to (but not including) the next `^## \[` line — manual notes between sections are preserved.
- **`_offer_commit_after_change(path, summary_label)`** is the manager's rule for any operation that writes to project files. Any new method that modifies a project's files MUST call this helper at the end. Silently no-ops when the project isn't a git repo or the working tree is still clean; otherwise prompts and opens `GitCommitDialog`.
- **`_open_commit_dialog(path)`** is the path-explicit version of `cmd_git_commit`. Use it from any flow that already knows the project path.

### Scaffolding / Shadow Links / CodeGraph

- **`_scaffold_git_hook(path)`** writes/merges a Claude Code Stop hook into `.claude/settings.json`. Idempotent — the hook command uses the **absolute path** to `auto-commit-helper.py` (quoted via `_shell_quote_win`) so it works correctly on paths with spaces. The idempotency check recognises (a) the current absolute form, (b) the old relative form `python ".claude/auto-commit-helper.py"`, and (c) the legacy bare-git oneliner — all three are upgraded in-place to the current form on re-run.
- **`DEFAULT_SHADOW_EXT_MAP` supports two key formats.** Dot-prefixed keys (`.zsc`) match by file extension; non-dot keys (`DECORATE`) match by exact filename, case-insensitive. Both use the same shadow filename logic: `original_path + suffix`. `update_gitignore_for_shadows` emits a glob for extension keys (`*.zsc.cpp`) and a literal name for name keys (`DECORATE.cpp`).
- **Shadow links are NTFS hardlinks** — zero extra disk space, update instantly with the source file, can be deleted without affecting the original. They only work on NTFS volumes. Do not add shadow link generation to any path that may be on FAT32/exFAT.
- **`CODEGRAPH_EXE` / `cfg.codegraph_exe` parallels `git_exe`** — the single source for the codegraph CLI path. **Empty string when not installed** (not the bare command name) so `if self._cfg.codegraph_exe:` cleanly tests installation. All codegraph subprocess calls must pass `[self._cfg.codegraph_exe, ...]` — never `["codegraph", ...]`.
- **`cmd_codegraph_init` uses `--index`** — matches `tokensave init` (single-step build).
- **CodeGraph auto-syncs only while its MCP server is running** — the file watcher is tied to the MCP server lifecycle. Edits made with Claude Code closed are not seen until the next session catches up. The right-click → 🧠 CodeGraph Sync command stays useful for forcing an incremental update.
- **The manager does NOT call `codegraph install`** — that's codegraph's own one-time MCP-config wizard. The user runs `npx @colbymchenry/codegraph` once globally. TokenSave Manager only handles per-project lifecycle (init/sync/status/remove).

### GitHub Setup

- **`GitHubSetupDialog`** is the GitHub onboarding wizard. Step 2 offers **Sign in to GitHub** (primary, `github.com/login`) and **Create free account** (secondary, `github.com/signup`). Checks git identity, remote URL, and `gh` CLI availability on open, then updates step indicators (✅/⚠️/ℹ️/⬜) live. The Create Release flow shells out to `gh release create` and is only shown when `shutil.which("gh")` returns a path. `_build()` is wrapped in a diagnostic try/except so any widget-creation failure surfaces as a messagebox rather than being swallowed by `pythonw`.

---

## Known Gaps / Roadmap

Items the manager currently lacks. Document them here so Claude doesn't try to "fill the gap" implicitly and so future sessions can pick them up intentionally.

| Gap | Notes |
|-----|-------|
| **tokensave branch support** | No UI for `tokensave branch add/list/gc` — must run from CLI |
| **Cross-platform support** | Windows-only (`os.startfile`, `CREATE_NO_WINDOW`, PowerShell build scripts) |
| **Git diff / patch view** | Git Log shows `--oneline` + `status --short` only; no inline diff or commit details |
| **Multi-repo awareness** | Projects with submodules or monorepos appear as a single entry |
