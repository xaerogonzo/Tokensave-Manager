"""The one-button release: real git against a local origin, a scripted GitHub."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from helpers import release_bump as rb
from helpers import release_flow as rf
from helpers import release_run as rr

GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None, reason="needs git")

CHANGELOG = "# Changelog\n\n## [Unreleased]\n\n## [1.0.0] — 2026-01-01\n\n- first\n"


@pytest.fixture(autouse=True)
def _isolated_temp(tmp_path, monkeypatch):
    monkeypatch.setattr(rr.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    for key, value in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@example.invalid"),
                       ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@example.invalid"),
                       ("GIT_CONFIG_GLOBAL", os.devnull)):
        monkeypatch.setenv(key, value)


def git(cwd, *args) -> str:
    return subprocess.run([GIT, "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def project(tmp_path) -> Path:
    origin, work = tmp_path / "origin.git", tmp_path / "proj"
    git(tmp_path, "init", "-q", "--bare", "-b", "master", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(work))
    files = {
        "pyproject.toml": '[project]\nname = "x"\nversion = "1.0.0"\n',
        "uv.lock": '[[package]]\nname = "dep"\nversion = "1.0.0"\n\n[[package]]\nname = "x"\nversion = "1.0.0"\n',
        "CITATION.cff": 'version: 1.0.0\ndate-released: "2026-01-01"\n',
        "CHANGELOG.md": CHANGELOG,
        "changelog.d/README.md": "how\n",
        "changelog.d/202602010000-thing-ab12.md": "### Added\n- **A thing.** Why.\n",
        "changelog.d/202602020000-misnamed.md": "### Fixed\n- **A bug.** Why.\n",
    }
    for rel, text in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_bytes(text.encode("utf-8"))
    git(work, "checkout", "-q", "-b", "master")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "init")
    git(work, "push", "-q", "-u", "origin", "master")
    return work


class Hub:
    """GitHub, scripted: real git underneath, `gh` answered from this object's state."""

    def __init__(self, project: Path):
        self.project = project
        self.pr: "dict | None" = None
        self.check = "SUCCESS"
        self.ci = "success"
        self.build = "success"
        self.calls: list = []

    def env(self) -> rf.Env:
        return rf.Env(git=GIT, gh="gh", python="python", run=self.run)

    def run(self, argv, cwd, timeout=90):
        self.calls.append(list(argv))
        if argv[0] != "gh":
            return rf.default_run(argv, cwd, timeout)
        ok = lambda data: rf.RunResult(json.dumps(data), "", 0)      # noqa: E731
        words = argv[1:3]
        if words == ["pr", "list"]:
            return ok([{"number": 7}] if self.pr else [])
        if words == ["pr", "create"]:
            branch = argv[argv.index("--head") + 1]
            self.pr = {"state": "OPEN", "branch": branch, "head": self._origin("rev-parse", branch), "merge": ""}
            return ok(None)
        if words == ["pr", "view"]:
            return ok({"state": self.pr["state"], "headRefOid": self.pr["head"], "mergeStateStatus": "CLEAN",
                       "mergeCommit": {"oid": self.pr["merge"]} if self.pr["merge"] else None,
                       "statusCheckRollup": [{"name": "t", "status": "COMPLETED", "conclusion": self.check}]})
        if words == ["pr", "checks"]:
            return rf.RunResult("[]", "", 0)
        if words == ["pr", "merge"]:
            assert argv[argv.index("--match-head-commit") + 1] == self.pr["head"]
            self._origin("update-ref", "refs/heads/master", self.pr["head"])
            self.pr.update(state="MERGED", merge=self.pr["head"])
            return ok(None)
        if words == ["run", "list"] and "--workflow" in argv:
            return ok([{"status": "completed", "conclusion": self.build, "url": "u", "event": "push"}])
        if words == ["run", "list"]:
            return ok([{"workflowName": "tests", "status": "completed", "conclusion": self.ci, "url": "u",
                        "event": "push"}])
        if words == ["release", "view"]:
            return ok({"isDraft": True, "url": "https://example.invalid/draft", "body": "notes", "assets": []})
        return rf.RunResult("", f"unscripted {argv}", 1)

    def _origin(self, *args) -> str:
        return git(self.project.parent / "origin.git", *args)


def shipper(hub, record, events):
    return rr.Shipper(hub.env(), str(hub.project), record, lambda *a: events.append(a), sleep=lambda _s: None)


def approved(hub, version="1.1.0"):
    prepared = rr.prepare(hub.env(), str(hub.project), version, today="2026-03-01")
    return prepared, rr.approve(hub.env(), str(hub.project), prepared.record, "**New**\n- A thing")


def test_prepare_bumps_everywhere_and_leaves_the_persons_folder_alone(project):
    (project / "pyproject.toml").write_text("my unfinished edit\n", encoding="utf-8")
    git(project, "checkout", "-q", "-b", "my-branch")
    prepared = rr.prepare(Hub(project).env(), str(project), "1.1.0", today="2026-03-01")
    root = Path(prepared.record.workdir)
    assert sorted(prepared.changed) == ["CITATION.cff", "pyproject.toml", "uv.lock"]
    assert 'name = "dep"\nversion = "1.0.0"' in (root / "uv.lock").read_text(encoding="utf-8")
    assert 'date-released: "2026-03-01"' in (root / "CITATION.cff").read_text(encoding="utf-8")
    assert "A thing." in prepared.entries and "A bug." in prepared.entries   # the misnamed one too
    assert [p.name for p in (root / "changelog.d").iterdir()] == ["README.md"]
    assert (project / "pyproject.toml").read_text(encoding="utf-8") == "my unfinished edit\n"
    assert git(project, "branch", "--show-current") == "my-branch"


def test_nothing_is_shipped_without_approval(project):
    hub = Hub(project)
    record = rr.prepare(hub.env(), str(project), "1.1.0").record
    with pytest.raises(rr.ReleaseError, match="not been approved"):
        shipper(hub, record, []).run()
    assert not [c for c in hub.calls if "push" in c]


def test_a_whole_release_ends_at_a_draft_and_never_publishes_or_forces(project):
    hub, events = Hub(project), []
    _prepared, record = approved(hub)
    run = shipper(hub, record, events)
    run.run()
    origin = project.parent / "origin.git"
    assert git(origin, "rev-parse", "v1.1.0^{commit}") == git(origin, "rev-parse", "master")
    notes = git(origin, "show", "master:CHANGELOG.md")
    assert notes.index("A thing\n") < notes.index("## [Details of 1.1.0]") < notes.index("A thing.")
    assert run.draft_url.endswith("/draft") and record.done
    assert [s for s, state, _t in events if state == "ok"] == [s for s, _l in rr.STEPS]
    # (removing this module's own temporary checkout is the one place `--force` appears)
    flat = [" ".join(c) for c in hub.calls if "worktree" not in c]
    assert not [c for c in flat if "--force" in c or " -f " in c or "release edit" in c or "release create" in c]
    assert not os.path.exists(record.workdir)


@pytest.mark.parametrize("attr,step", [("check", "checks"), ("ci", "ci"), ("build", "build")])
def test_a_failure_stops_there_and_continue_resumes(project, attr, step):
    hub, events = Hub(project), []
    _prepared, record = approved(hub)
    setattr(hub, attr, "FAILURE" if attr == "check" else "failure")
    with pytest.raises(rr.ReleaseError):
        shipper(hub, record, events).run()
    assert events[-1][:2] == (step, "fail")
    tagged = git(project.parent / "origin.git", "tag")
    assert tagged == ("v1.1.0" if step == "build" else "")   # no tag unless everything before it passed
    setattr(hub, attr, "SUCCESS" if attr == "check" else "success")
    saved = rr.load_record(hub.env(), str(project))
    assert saved.approved and not saved.done
    shipper(hub, saved, []).run()
    assert git(project.parent / "origin.git", "tag") == "v1.1.0"
    assert sum(c[1:3] == ["pr", "create"] for c in hub.calls) == 1


def test_a_version_already_tagged_or_not_newer_is_refused(project):
    env = Hub(project).env()
    with pytest.raises(rr.ReleaseError, match="not newer"):
        rr.prepare(env, str(project), "0.9.0")
    assert git(project, "worktree", "list").count("tokensave-release") == 0
    git(project, "tag", "v2.0.0")
    git(project, "push", "-q", "origin", "v2.0.0")
    with pytest.raises(rr.ReleaseError, match="already tagged"):
        rr.prepare(env, str(project), "2.0.0")


def test_the_marker_goes_in_when_the_projects_script_reads_it(tmp_path):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "release_info.py").write_text("# release-notes-end\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_bytes(b"## [Unreleased]\r\n\r\n## [1.1.0] - d\r\n\r\n### Added\r\n- a\r\n")
    rb.add_summary(tmp_path, "1.1.0", "short")
    text = (tmp_path / "CHANGELOG.md").read_bytes()
    assert b"short\r\n\r\n<!-- release-notes-end -->\r\n\r\n### Added" in text
    with pytest.raises(rb.ReleaseEditError):
        rb.add_summary(tmp_path, "1.1.0", "## a heading would end the section")


def test_the_suggestion_follows_githubs_tags_not_the_folder(project):
    env = Hub(project).env()
    assert rr.last_release(env, str(project)) == ""
    for tag in ("v1.9.0", "v1.10.0", "v2.0.0-rc1"):
        git(project, "tag", tag)
        git(project, "push", "-q", "origin", tag)
    (project / "pyproject.toml").write_text("unfinished", encoding="utf-8")
    assert rr.last_release(env, str(project)) == "1.10.0" and rb.next_version("1.10.0") == "1.11.0"


def test_a_broken_settings_file_on_the_persons_branch_does_not_matter(project):
    (project / "release-flow.json").write_text("{", encoding="utf-8")
    assert rr.prepare(Hub(project).env(), str(project), "1.1.0").record.version == "1.1.0"


def test_continue_restores_a_checkout_that_was_cleaned_up(project):
    hub = Hub(project)
    _prepared, record = approved(hub)
    hub.ci = "failure"
    with pytest.raises(rr.ReleaseError):
        shipper(hub, record, []).run()
    rr.discard_workdir(hub.env(), str(project), record.workdir)
    hub.ci = "success"
    shipper(hub, record, []).run()
    assert record.done
