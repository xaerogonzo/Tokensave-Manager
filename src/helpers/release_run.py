"""release_run -- take a project from "I want version X" to a draft release on GitHub.

For a project whose `release.yml` drafts from a tag. Two halves, with a person between them:

  `prepare`  builds the version bump and changelog in a temporary checkout of origin's default
             branch, so the person's own folder, branch and uncommitted work do not matter.
  `ship`     runs only after they approve the summary: commit, push a release branch, open the
             pull request, wait for checks, merge exactly that commit, wait for CI, push the tag,
             wait for the build, check the draft.

The approval covers that merge and that tag, nothing else. Nothing here publishes a release,
force-pushes, or deletes anything on the remote. Every step of `ship` first looks at whether it
has already happened, so pressing Continue after a failure or a restart resumes.

Unknown is never a pass: a check that could not be read, or checks that never appeared, stop the
run with the reason.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Callable

from helpers import release_bump as rb
from helpers import release_flow as rfl
from helpers import release_postcheck as rpc
from helpers.gh_ci_status import FAILED, RUNNING, SUCCESS, classify_run

POLL_SECONDS = 30
_BAD = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"}

STEPS = (("commit", "Commit the release"), ("push", "Push the release branch"),
         ("pr", "Open the pull request"), ("checks", "Wait for its checks"), ("merge", "Merge it"),
         ("ci", "Wait for CI on the merged commit"), ("tag", "Push the tag"),
         ("build", "Wait for the release build"), ("verify", "Check the draft"))


class ReleaseError(RuntimeError):
    """This step cannot go on. The message is what the person reads."""


class Stopped(Exception):
    """The person stopped waiting."""


@dataclass
class Record:
    """What survives closing the window. Lives in the git common dir, never tracked."""

    version: str = ""
    workdir: str = ""
    base: str = ""
    summary: str = ""
    approved: bool = False
    head: str = ""
    branch: str = ""
    pr: int = 0
    merged: str = ""
    done: bool = False

    @property
    def tag(self) -> str:
        return f"v{self.version}"


@dataclass
class Prepared:
    record: Record
    entries: str
    changed: "list[str]"
    folded: "list[str]"


# ── plumbing ─────────────────────────────────────────────────────────────

def _call(env: rfl.Env, path: str, argv: list, what: str) -> str:
    res = env.call(path, argv)
    if res.rc != 0:
        raise ReleaseError(f"{what} failed: {res.text[-600:] or f'exit {res.rc}'}")
    return res.out.strip()


def _call_json(env: rfl.Env, path: str, argv: list, what: str):
    out = _call(env, path, argv, what)
    try:
        return json.loads(out or "null")
    except ValueError as exc:
        raise ReleaseError(f"{what} gave unreadable output: {out[:200]}") from exc


def _record_file(env: rfl.Env, path: str) -> Path:
    common = _call(env, path, ["git", "rev-parse", "--git-common-dir"], "reading the repository")
    return Path(path, common, "tokensave", "release-run.json")


def load_record(env: rfl.Env, path: str) -> "Record | None":
    try:
        data = json.loads(_record_file(env, path).read_text(encoding="utf-8"))
        return Record(**data)
    except (OSError, ValueError, TypeError, ReleaseError):
        return None


def save_record(env: rfl.Env, path: str, record: Record) -> None:
    file = _record_file(env, path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(asdict(record), indent=2), encoding="utf-8")


def config_for(path: str) -> rfl.FlowConfig:
    """The project's release config; `src/constants.py`'s APP_VERSION when it names none."""
    cfg, problems = rfl.load_config(path)
    if problems:
        raise ReleaseError("; ".join(problems))
    constants = os.path.join(path, "src", "constants.py")
    if cfg.source == "defaults" and os.path.isfile(constants):
        with open(constants, encoding="utf-8") as handle:
            if "APP_VERSION = " in handle.read():
                cfg = rfl.FlowConfig(**{**cfg.__dict__, "version_file": "src/constants.py",
                                        "version_regex": r'(?m)^APP_VERSION = "([\d.]+)"'})
    return cfg


def current_version(path: str) -> str:
    version, problem = rfl.read_version(path, config_for(path))
    if problem:
        raise ReleaseError(problem)
    return version


def last_release(env: rfl.Env, path: str) -> str:
    """The newest `vX.Y.Z` tag on GitHub, without the `v`; "" when there is none or it cannot be asked."""
    res = env.call(path, ["git", "ls-remote", "--tags", "--refs", "origin", "v*"])
    found = [line.rsplit("/v", 1)[-1] for line in res.out.splitlines()] if res.rc == 0 else []
    versions = [v for v in found if rb.VERSION_RE.match(v)]
    return max(versions, key=rb.parse_version) if versions else ""


# ── prepare ──────────────────────────────────────────────────────────────

def _default_branch(env: rfl.Env, path: str, cfg: rfl.FlowConfig) -> str:
    if cfg.default_branch:
        return cfg.default_branch
    res = env.call(path, ["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
    if res.rc == 0 and res.out.strip().startswith("origin/"):
        return res.out.strip()[len("origin/"):]
    return "master"


def discard_workdir(env: rfl.Env, path: str, workdir: str) -> None:
    """Remove a checkout this module made (only ever under its own temp folder)."""
    if workdir and os.path.basename(os.path.dirname(workdir)) == "tokensave-release":
        env.call(path, ["git", "worktree", "remove", "--force", workdir])
        shutil.rmtree(workdir, ignore_errors=True)
        env.call(path, ["git", "worktree", "prune"])


def prepare(env: rfl.Env, path: str, version: str, *, today: str = "",
            say: Callable[[str], None] = lambda _m: None) -> Prepared:
    """Bump and fold in a fresh checkout of origin's default branch. Changes nothing outside it."""
    rb.parse_version(version)
    today = today or date.today().isoformat()
    say("Reading origin…")
    _call(env, path, ["git", "fetch", "origin", "--tags"], "git fetch")
    if _call(env, path, ["git", "ls-remote", "--tags", "origin", f"refs/tags/v{version}"], "asking origin"):
        raise ReleaseError(f"v{version} is already tagged on GitHub; pick a newer version")
    base = _default_branch(env, path, rfl.load_config(path)[0])

    old = load_record(env, path)
    if old:
        discard_workdir(env, path, old.workdir)
    name = f"{os.path.basename(os.path.normpath(path))}-{version}"
    workdir = os.path.join(tempfile.gettempdir(), "tokensave-release", name)
    discard_workdir(env, path, workdir)
    os.makedirs(os.path.dirname(workdir), exist_ok=True)
    say("Making a temporary checkout…")
    _call(env, path, ["git", "worktree", "add", "--detach", workdir, f"origin/{base}"], "making the checkout")

    root = Path(workdir)
    cfg = config_for(workdir)
    present = current_version(workdir)
    changed: "list[str]" = []
    say(f"Changing {present} to {version}…")
    try:
        if present != version:   # equal: an earlier pull request already bumped it
            changed = rb.bump_versions(root, present, version, today, cfg.version_file, cfg.version_regex)
        say("Folding the changelog…")
        folded = _fold(env, workdir, cfg)
        entries = rb.cut_section(root, version, today)
    except (rb.ReleaseEditError, OSError, ReleaseError) as exc:
        discard_workdir(env, path, workdir)   # a failed attempt leaves nothing behind
        raise ReleaseError(str(exc)) from exc
    record = Record(version=version, workdir=workdir, base=base)
    save_record(env, path, record)
    return Prepared(record, entries, changed, folded)


def _fold(env: rfl.Env, workdir: str, cfg: rfl.FlowConfig) -> "list[str]":
    """The project's own build scripts first, then whatever they left behind."""
    root = Path(workdir)
    for script in ("tools/changelog.py", "scripts/changelog.py"):
        if (root / script).is_file() and (root / "changelog.d").is_dir():
            _call(env, workdir, ["python", script, "build"], script)
            break
    if (root / "scripts" / "readme_fragments.py").is_file():
        _call(env, workdir, ["python", "scripts/readme_fragments.py", "build"], "folding the README entries")
    return rb.fold_leftovers(root)


# ── approve ──────────────────────────────────────────────────────────────

def approve(env: rfl.Env, path: str, record: Record, summary: str) -> Record:
    """The person's click: write their summary into the changelog and remember they approved."""
    if record.approved:
        return record
    try:
        rb.add_summary(Path(record.workdir), record.version, summary)
    except (rb.ReleaseEditError, OSError) as exc:
        raise ReleaseError(str(exc)) from exc
    record.summary = summary
    record.approved = True
    save_record(env, path, record)
    return record


# ── ship ─────────────────────────────────────────────────────────────────

class Shipper:
    """Runs the approved release. `report(step_id, state, text)`: state is run, ok or fail."""

    def __init__(self, env: rfl.Env, path: str, record: Record,
                 report: Callable[[str, str, str], None], stop: "threading.Event | None" = None,
                 sleep: "Callable[[float], None] | None" = None, clock: Callable[[], float] = time.monotonic):
        self.env, self.path, self.rec, self.report = env, path, record, report
        self.stop = stop or threading.Event()
        self._sleep = sleep or (lambda s: self.stop.wait(s))
        self._clock = clock
        self.draft_url = ""

    def run(self) -> None:
        if not self.rec.approved:
            raise ReleaseError("the release has not been approved")
        self._ensure_workdir()
        for step, _label in STEPS:
            if self.stop.is_set():
                raise Stopped()
            self.report(step, "run", "")
            try:
                text = getattr(self, f"_{step}")()
            except ReleaseError as exc:
                self.report(step, "fail", str(exc))
                raise
            save_record(self.env, self.path, self.rec)
            self.report(step, "ok", text)
        self.rec.done = True
        save_record(self.env, self.path, self.rec)
        discard_workdir(self.env, self.path, self.rec.workdir)

    def _ensure_workdir(self) -> None:
        """The temporary checkout may have been cleaned up since the last attempt."""
        rec = self.rec
        if os.path.isdir(rec.workdir):
            return
        if not rec.head:
            raise ReleaseError("the prepared files are gone; press Prepare again")
        self.env.call(self.path, ["git", "worktree", "prune"])
        _call(self.env, self.path, ["git", "worktree", "add", "--detach", rec.workdir, rec.head],
              "restoring the checkout")

    def _wait(self, step: str, probe: Callable[[], "tuple[bool, str]"], limit: float) -> str:
        """Call `probe` until it says done. It raises ReleaseError for a definite failure."""
        start = self._clock()
        while True:
            done, text = probe()
            if done:
                return text
            if self._clock() - start > limit:
                raise ReleaseError(f"gave up after {int(limit // 60)} minutes: {text}. Press Continue to keep waiting.")
            self.report(step, "run", text)
            self._sleep(POLL_SECONDS)
            if self.stop.is_set():
                raise Stopped()

    # each step returns the line shown beside it

    def _commit(self) -> str:
        rec = self.rec
        if rec.head:
            return rec.head[:10]
        cfg = config_for(rec.workdir)
        for argv in (cfg.tag_check, cfg.notes_check, cfg.fragments_check):
            if argv:
                _call(self.env, rec.workdir, [a.replace("{tag}", rec.tag) for a in argv],
                      f"the project's check `{' '.join(argv[1:3])}`")
        _call(self.env, rec.workdir, ["git", "add", "-u"], "staging")
        if self.env.call(rec.workdir, ["git", "diff", "--cached", "--quiet"]).rc != 0:
            _call(self.env, rec.workdir, ["git", "commit", "-m", f"Release {rec.version}"], "committing")
        rec.head = _call(self.env, rec.workdir, ["git", "rev-parse", "HEAD"], "reading the commit")
        rec.branch = f"release/{rec.version}-{rec.head[:8]}"
        return rec.head[:10]

    def _push(self) -> str:
        rec = self.rec
        if not rec.merged:
            _call(self.env, self.path, ["git", "push", "origin", f"{rec.head}:refs/heads/{rec.branch}"],
                  "pushing the release branch")
        return rec.branch

    def _pr(self) -> str:
        rec = self.rec
        if not rec.pr:
            found = _call_json(self.env, self.path, ["gh", "pr", "list", "--head", rec.branch, "--state", "all",
                                                     "--json", "number"], "listing pull requests")
            if not found:
                _call(self.env, self.path, ["gh", "pr", "create", "--base", rec.base, "--head", rec.branch,
                                            "--title", f"Release {rec.version}", "--body", rec.summary],
                      "opening the pull request")
                found = _call_json(self.env, self.path, ["gh", "pr", "list", "--head", rec.branch, "--state",
                                                         "all", "--json", "number"], "listing pull requests")
            if not found:
                raise ReleaseError("the pull request was not found after creating it")
            rec.pr = int(found[0]["number"])
        return f"#{rec.pr}"

    def _view_pr(self) -> dict:
        data = _call_json(self.env, self.path, ["gh", "pr", "view", str(self.rec.pr), "--json",
                                                "state,statusCheckRollup,mergeStateStatus,mergeCommit,headRefOid"],
                          "reading the pull request")
        if not isinstance(data, dict):
            raise ReleaseError("the pull request could not be read")
        return data

    def _checks(self) -> str:
        seen = {"count": -1}
        start = self._clock()

        def probe():
            data = self._view_pr()
            if data.get("state") == "MERGED":
                return True, "already merged"
            if data.get("state") != "OPEN":
                raise ReleaseError("the pull request was closed without merging")
            checks = [c for c in data.get("statusCheckRollup") or [] if isinstance(c, dict)]
            pending = [c for c in checks
                       if (c.get("status") not in (None, "COMPLETED")) or c.get("state") in ("PENDING", "EXPECTED")]
            if not checks:
                if self._clock() - start > 300:
                    raise ReleaseError("no checks ran on the pull request, so nothing shows it is safe to merge")
                return False, "waiting for checks to start"
            # Two looks with the same number of checks, or a slow one has not registered yet.
            stable, seen["count"] = seen["count"] == len(checks), len(checks)
            if pending or not stable or data.get("mergeStateStatus") == "BLOCKED":
                return False, f"{len(checks) - len(pending)} of {len(checks)} finished"
            bad = [c for c in checks if (c.get("conclusion") or c.get("state") or "") in _BAD]
            if bad and not self._required_pass():
                names = ", ".join(str(c.get("name") or c.get("context")) for c in bad[:4])
                raise ReleaseError(f"checks failed: {names}. Fix them (or re-run them on GitHub), then Continue.")
            return True, f"{len(checks) - len(bad)} passed"

        return self._wait("checks", probe, 2 * 3600)

    def _required_pass(self) -> bool:
        res = self.env.call(self.path, ["gh", "pr", "checks", str(self.rec.pr), "--required", "--json", "bucket"])
        try:
            rows = json.loads(res.out or "null")
        except ValueError:
            return False
        return bool(rows) and all(r.get("bucket") in ("pass", "skipping") for r in rows)

    def _merge(self) -> str:
        rec = self.rec
        data = self._view_pr()
        if data.get("state") != "MERGED":
            base = ["gh", "pr", "merge", str(rec.pr), "--match-head-commit", rec.head]
            res = self.env.call(self.path, base + ["--squash"])
            if res.rc != 0 and "squash" in res.text.lower():
                res = self.env.call(self.path, base + ["--merge"])
            if res.rc != 0:
                raise ReleaseError(f"merging failed: {res.text[-600:]}")
            data = self._view_pr()
        if data.get("headRefOid") and data["headRefOid"] != rec.head:
            raise ReleaseError("the merged pull request holds commits you did not approve; not tagging it")
        sha = (data.get("mergeCommit") or {}).get("oid") or ""
        if data.get("state") != "MERGED" or not sha:
            raise ReleaseError("GitHub has not reported the merge yet; press Continue in a minute")
        rec.merged = sha
        return sha[:10]

    def _ci(self) -> str:
        cfg = config_for(self.rec.workdir)
        seen = {"count": -1}
        start = self._clock()

        def probe():
            runs = _call_json(self.env, self.path, ["gh", "run", "list", "--commit", self.rec.merged, "--limit", "50",
                                                    "--json", "workflowName,status,conclusion,url,event"],
                              "listing CI runs")
            # `dynamic` is Dependabot's own jobs, not a test of this code.
            runs = [r for r in runs or [] if r.get("event") != "dynamic" and r.get("workflowName") != cfg.workflow_name]
            if not runs:
                if self._clock() - start > 600:
                    raise ReleaseError("no CI ran on the merged commit, so it cannot be tagged")
                return False, "waiting for CI to start"
            states = [classify_run(r) for r in runs]
            if FAILED in states:
                bad = runs[states.index(FAILED)]
                raise ReleaseError(f"{bad.get('workflowName')} failed: {bad.get('url')}. Re-run it, then Continue.")
            stable, seen["count"] = seen["count"] == len(runs), len(runs)
            if RUNNING in states or not stable or SUCCESS not in states:
                return False, f"{states.count(SUCCESS)} of {len(runs)} green"
            return True, f"{states.count(SUCCESS)} green"

        return self._wait("ci", probe, 2 * 3600)

    def _tag(self) -> str:
        rec = self.rec
        remote, problem = rfl.remote_tag(self.env, self.path, rec.tag)
        if problem:
            raise ReleaseError(f"could not ask GitHub about {rec.tag}: {problem}")
        if remote:
            if remote != rec.merged:
                raise ReleaseError(f"{rec.tag} is already on GitHub at another commit ({remote[:10]})")
            return f"{rec.tag} was already pushed"
        _call(self.env, self.path, ["git", "fetch", "origin"], "git fetch")
        local = self.env.call(self.path, ["git", "rev-parse", "--verify", "-q", f"refs/tags/{rec.tag}^{{commit}}"])
        if local.rc == 0 and local.out.strip() != rec.merged:
            raise ReleaseError(f"your checkout already has a tag {rec.tag} on another commit; delete it "
                               f"(git tag -d {rec.tag}), then Continue")
        if local.rc != 0:
            message = config_for(self.rec.workdir).tag_message.replace("{version}", rec.version)
            _call(self.env, self.path, ["git", "tag", "-a", rec.tag, rec.merged, "-m", message], "tagging")
        _call(self.env, self.path, ["git", "push", "origin", f"refs/tags/{rec.tag}"], "pushing the tag")
        return f"{rec.tag} pushed"

    def _build(self) -> str:
        workflow = config_for(self.rec.workdir).workflow.rsplit("/", 1)[-1]
        start = self._clock()

        def probe():
            runs = _call_json(self.env, self.path, ["gh", "run", "list", "--workflow", workflow, "--commit",
                                                    self.rec.merged, "--limit", "5", "--json",
                                                    "status,conclusion,url,event"], "listing release runs")
            runs = [r for r in runs or [] if r.get("event") == "push"]
            if not runs:
                if self._clock() - start > 900:
                    raise ReleaseError("the release workflow did not start for the tag")
                return False, "waiting for the build to start"
            if runs[0].get("status") != "completed":
                return False, "building"
            if runs[0].get("conclusion") != "success":
                raise ReleaseError(f"the release build failed: {runs[0].get('url')}. Re-run it, then Continue.")
            return True, "built and tested"

        return self._wait("build", probe, 3 * 3600)

    def _verify(self) -> str:
        cfg = config_for(self.rec.workdir)
        pre = rfl.Preflight()
        pre.state.tag, pre.state.version = self.rec.tag, self.rec.version
        checks = rpc.verify_draft(self.env, self.path, cfg, pre, self.rec.merged)
        self.draft_url = next((c.fix for c in checks if c.id == "draft" and c.fix), "")
        bad = [c for c in checks if c.status in (rfl.FAIL, rfl.UNKNOWN) or (c.id == "draft" and c.status != rfl.OK)]
        if bad:
            raise ReleaseError("; ".join(f"{c.label}: {c.detail}" for c in bad))
        unchecked = [c.detail for c in checks if c.status == rfl.WARN]
        return unchecked[0] if unchecked else "files present"


# ── the summary ──────────────────────────────────────────────────────────

_PROMPT = """Write the release notes summary for version {version} of this program, for its users.
Use short headed groups with bullet points (bold text for a group name, never markdown headings),
at most 350 words. Say only what the entries below say; do not claim anything was tested that they
do not say was. Reply with the summary only.

CHANGELOG ENTRIES:
{entries}
"""


def fallback_summary(entries: str) -> str:
    titles = [line.lstrip("#- ").strip() for line in entries.splitlines() if line.startswith(("### ", "- **"))]
    titles = [t for t in titles if t not in ("Added", "Changed", "Fixed", "Removed")]
    return "\n".join(f"- {t[:200]}" for t in titles[:25]) or "- See the changelog."


def draft_summary(cfg, version: str, entries: str) -> "tuple[str, str]":
    """(summary, note). The configured agent drafts it; the person edits it either way."""
    from helpers.agent_cli import call_print, get_last_cli_error

    resolution = cfg.resolve_agent_cli("draft_pr")
    if getattr(resolution, "state", "") != "ok":
        return fallback_summary(entries), "No coding agent is set up, so this is a list of the entry titles."
    text = call_print(resolution.spec, resolution.exe, _PROMPT.format(version=version, entries=entries[:60_000]),
                      timeout=240, cwd=tempfile.gettempdir())
    if not text:
        return fallback_summary(entries), f"The agent could not draft it ({get_last_cli_error()}); these are the entry titles."
    return text, f"Drafted by {resolution.spec.label}. Check it before you approve."
