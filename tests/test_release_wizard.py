"""tests/test_release_wizard.py — tagging, and stopping when a step fails.

The Release Wizard was the largest untested dialog that performs irreversible
outward-facing actions: it tags, pushes, and creates a GitHub release. It is
also what the currently-deferred release will eventually be cut with.

Two things are worth pinning, and neither needs a window:

* **the tag it computes**, because everything downstream is named after it;
* **that the pipeline stops at the first failed step**. The steps run in a
  fixed order and each returns a bool. If a failure did not halt the rest, a
  CHANGELOG patch that failed would still be followed by a commit, a tag, a
  push and a published release — announcing a version whose notes never
  landed, with the tag already gone to the remote.

Instances are built with `object.__new__` and only the attributes the method
under test reads. Standing up the real dialog needs an App parent (it reaches
`self._app._git`), and that would test Tk plumbing rather than the release
logic.
"""
from __future__ import annotations

import pytest

tk = pytest.importorskip("tkinter")

import dialogs.release_wizard as rw
from dialogs.release_wizard import ReleaseWizardDialog, _ReleaseCtx
from helpers.changelog_fragments import Collected


class _Var:
    """Stand-in for a tk Variable — the methods under test only call get()."""

    def __init__(self, value=""):
        self._value = value

    def get(self):
        return self._value


def _bare(**attrs) -> ReleaseWizardDialog:
    """An instance with no Tk behind it, carrying only what is needed."""
    dialog = object.__new__(ReleaseWizardDialog)
    for key, value in attrs.items():
        setattr(dialog, key, value)
    return dialog


# ── the tag everything else is named after ──────────────────────────────

@pytest.mark.parametrize("bump,expected", [
    ("major", "v2.0.0"),
    ("minor", "v1.3.0"),
    ("patch", "v1.2.4"),
])
def test_the_bump_radio_drives_the_next_tag(bump, expected):
    dialog = _bare(_override_var=_Var(""), _bump_var=_Var(bump),
                   _last_tag="v1.2.3")
    assert dialog._next_tag() == expected


def test_an_explicit_override_beats_the_radio():
    dialog = _bare(_override_var=_Var("v9.9.9"), _bump_var=_Var("patch"),
                   _last_tag="v1.2.3")
    assert dialog._next_tag() == "v9.9.9"


def test_an_override_without_the_v_prefix_gains_one():
    """Existing tags are `vX.Y.Z`; a bare number would sort and match oddly."""
    dialog = _bare(_override_var=_Var("2.0.0"), _bump_var=_Var("patch"),
                   _last_tag="v1.2.3")
    assert dialog._next_tag() == "v2.0.0"


def test_surrounding_whitespace_in_the_override_is_ignored():
    dialog = _bare(_override_var=_Var("  v3.1.0  "), _bump_var=_Var("patch"),
                   _last_tag="v1.2.3")
    assert dialog._next_tag() == "v3.1.0"


def test_a_repo_with_no_tags_starts_at_v0_1_0():
    """Not v0.0.1.

    A patch bump of the v0.0.0 placeholder would give v0.0.1, which reads as
    "the first release is a bugfix" — and leaves no room to describe the one
    after it as a feature.
    """
    dialog = _bare(_override_var=_Var(""), _bump_var=_Var("patch"),
                   _last_tag=None)
    assert dialog._next_tag() == "v0.1.0"


def test_an_untagged_repo_still_honours_an_override():
    dialog = _bare(_override_var=_Var("v1.0.0"), _bump_var=_Var("patch"),
                   _last_tag=None)
    assert dialog._next_tag() == "v1.0.0"


# ── the pipeline halts at the first failure ─────────────────────────────

def _pipeline_dialog(failing_step: "str | None", calls: list):
    """A dialog whose publish steps all record and succeed, bar one."""
    names = ["_pub_build", "_pub_zip", "_pub_write_notes",
             "_pub_patch_changelog", "_pub_stage_commit", "_pub_tag",
             "_pub_push", "_pub_gh_release"]
    dialog = _bare()
    for name in names:
        def _step(ctx, _n=name):
            calls.append(_n)
            return _n != failing_step
        setattr(dialog, name, _step)
    return dialog, names


def test_every_step_runs_when_none_fails(mocker):
    calls: list = []
    dialog, names = _pipeline_dialog(None, calls)
    # Steps 9 and 10 (cleanup + close) touch Tk and the App; stub them out.
    mocker.patch.object(ReleaseWizardDialog, "_set_status")
    mocker.patch.object(ReleaseWizardDialog, "_post_after")
    dialog._app = mocker.MagicMock()

    dialog._publish_worker("v1.0.0", "Title", "notes")

    assert calls == names


@pytest.mark.parametrize("failing", [
    "_pub_build", "_pub_zip", "_pub_write_notes", "_pub_patch_changelog",
    "_pub_stage_commit", "_pub_tag", "_pub_push",
])
def test_a_failed_step_stops_everything_after_it(failing, mocker):
    """The irreversibility ladder: each later step is harder to take back.

    A CHANGELOG patch that failed must not be followed by a commit, a tag, a
    push and a GitHub release — which would announce a version whose notes
    never landed, with the tag already on the remote.
    """
    calls: list = []
    dialog, names = _pipeline_dialog(failing, calls)
    mocker.patch.object(ReleaseWizardDialog, "_set_status")
    mocker.patch.object(ReleaseWizardDialog, "_post_after")
    dialog._app = mocker.MagicMock()

    dialog._publish_worker("v1.0.0", "Title", "notes")

    assert calls == names[:names.index(failing) + 1]


def test_a_failure_never_reaches_the_success_report(mocker):
    """No "published" message, and the wizard stays open on the failure."""
    calls: list = []
    dialog, _names = _pipeline_dialog("_pub_tag", calls)
    status = mocker.patch.object(ReleaseWizardDialog, "_set_status")
    close = mocker.patch.object(ReleaseWizardDialog, "_post_after")
    dialog._app = mocker.MagicMock()

    dialog._publish_worker("v1.0.0", "Title", "notes")

    assert not any("published" in str(c).lower()
                   for c in status.call_args_list)
    close.assert_not_called()


# ── the CHANGELOG step honours its checkbox ─────────────────────────────

def test_the_changelog_step_is_skipped_when_unticked(mocker):
    """Opting out must not silently patch the file anyway."""
    patcher = mocker.patch("dialogs.release_wizard.insert_changelog_release")
    dialog = _bare(_sync_cl_var=_Var(False), _has_changelog=True)
    ctx = _ReleaseCtx(tag="v1.0.0", title="T", notes="n")

    assert dialog._pub_patch_changelog(ctx) is True
    patcher.assert_not_called()
    assert ctx.staged_files == []


def test_the_changelog_step_is_skipped_when_there_is_no_changelog(mocker):
    patcher = mocker.patch("dialogs.release_wizard.insert_changelog_release")
    dialog = _bare(_sync_cl_var=_Var(True), _has_changelog=False)
    ctx = _ReleaseCtx(tag="v1.0.0", title="T", notes="n")

    assert dialog._pub_patch_changelog(ctx) is True
    patcher.assert_not_called()


def test_a_patched_changelog_is_staged_for_the_release_commit(mocker):
    """Otherwise the tag points at a commit without its own release notes."""
    mocker.patch("dialogs.release_wizard.insert_changelog_release",
                 return_value=(True, "inserted"))
    mocker.patch.object(ReleaseWizardDialog, "_set_status")
    dialog = _bare(_sync_cl_var=_Var(True), _has_changelog=True,
                   _changelog_path="CHANGELOG.md", _app=mocker.MagicMock(),
                   _frag=Collected())
    ctx = _ReleaseCtx(tag="v1.0.0", title="T", notes="n")

    assert dialog._pub_patch_changelog(ctx) is True
    assert ctx.staged_files == ["CHANGELOG.md"]


def test_the_version_written_to_the_changelog_has_no_v_prefix(mocker):
    """`## [1.0.0]` — Keep-a-Changelog headings carry the bare number."""
    patcher = mocker.patch("dialogs.release_wizard.insert_changelog_release",
                           return_value=(True, "inserted"))
    mocker.patch.object(ReleaseWizardDialog, "_set_status")
    dialog = _bare(_sync_cl_var=_Var(True), _has_changelog=True,
                   _changelog_path="CHANGELOG.md", _app=mocker.MagicMock(),
                   _frag=Collected())

    dialog._pub_patch_changelog(_ReleaseCtx(tag="v1.0.0", title="T",
                                            notes="n"))

    assert patcher.call_args[0][1] == "1.0.0"


def test_a_failed_changelog_patch_aborts_and_keeps_the_notes(mocker):
    """The notes temp file is the user's only copy if the wizard closes."""
    mocker.patch("dialogs.release_wizard.insert_changelog_release",
                 return_value=(False, "no [Unreleased] section"))
    mocker.patch.object(ReleaseWizardDialog, "_set_status")
    fail = mocker.patch.object(ReleaseWizardDialog, "_fail")
    dialog = _bare(_sync_cl_var=_Var(True), _has_changelog=True,
                   _changelog_path="CHANGELOG.md", _app=mocker.MagicMock(),
                   _frag=Collected())
    ctx = _ReleaseCtx(tag="v1.0.0", title="T", notes="n")
    ctx.notes_file = "/tmp/notes.md"

    assert dialog._pub_patch_changelog(ctx) is False
    assert fail.call_args.kwargs["keep_temp"] is True
    assert fail.call_args.kwargs["temp_path"] == "/tmp/notes.md"


# ── build-script detection ──────────────────────────────────────────────

def test_powershell_build_script_wins_over_batch(tmp_path):
    (tmp_path / "build.ps1").write_text("", encoding="utf-8")
    (tmp_path / "build.bat").write_text("", encoding="utf-8")
    assert _bare(_path=str(tmp_path))._detect_build_script() == "build.ps1"


def test_batch_is_used_when_there_is_no_powershell_script(tmp_path):
    (tmp_path / "build.bat").write_text("", encoding="utf-8")
    assert _bare(_path=str(tmp_path))._detect_build_script() == "build.bat"


def test_no_build_script_is_reported_as_none(tmp_path):
    assert _bare(_path=str(tmp_path))._detect_build_script() is None


# ── the [Unreleased] probe ──────────────────────────────────────────────

def test_an_unreleased_section_is_detected(tmp_path):
    cl = tmp_path / "CHANGELOG.md"
    cl.write_text("# Changelog\n\n## [Unreleased]\n\n- thing\n",
                  encoding="utf-8")
    assert _bare(_changelog_path=str(cl))._changelog_has_unreleased() is True


def test_a_changelog_without_an_unreleased_section_is_reported_as_such(tmp_path):
    cl = tmp_path / "CHANGELOG.md"
    cl.write_text("# Changelog\n\n## [1.0.0]\n", encoding="utf-8")
    assert _bare(_changelog_path=str(cl))._changelog_has_unreleased() is False


def test_a_missing_changelog_is_not_an_error(tmp_path):
    """Plenty of projects have none; the wizard must still open."""
    missing = str(tmp_path / "nope.md")
    assert _bare(_changelog_path=missing)._changelog_has_unreleased() is False


# ── what Publish asks, and what it refuses ──────────────────────────────

class _Text:
    def get(self, *_args):
        return "release notes"


def _publish_dialog(mocker, *, sync, has_changelog=True):
    dialog = _bare(_publishing=False, _sync_cl_var=_Var(sync),
                   _has_changelog=has_changelog, _frag=Collected(), _title_var=_Var(""), _notes_txt=_Text(),
                   _run_build_var=_Var(False))
    dialog._next_tag = lambda: "v2.7.0"
    dialog._publish_btn = mocker.MagicMock()
    dialog._app = mocker.MagicMock()
    return dialog


def test_the_ordinary_confirmation_is_unchanged_for_a_project_without_the_workflow(mocker):
    box = mocker.patch.object(rw, "messagebox")
    mocker.patch.object(rw.threading, "Thread")
    box.askyesno.return_value = False
    _publish_dialog(mocker, sync=False)._on_publish()
    text = box.askyesno.call_args[0][1]
    assert "gh release create" in text and "Zip dist/" in text


def test_the_wizard_refuses_notes_github_would_reject_before_changing_anything(mocker):
    box = mocker.patch.object(rw, "messagebox")
    thread = mocker.patch.object(rw.threading, "Thread")
    dialog = _publish_dialog(mocker, sync=True)
    dialog._notes_txt = type("T", (), {"get": lambda self, *a: "x" * (rw.RELEASE_NOTES_LIMIT + 1)})()
    dialog._on_publish()
    assert "too long" in box.showwarning.call_args[0][0] and "125,000" in box.showwarning.call_args[0][1]
    box.askyesno.assert_not_called()
    thread.assert_not_called()


# ── opening the real dialog ─────────────────────────────────────────────
#
# Every test above stands a bare instance in for the dialog, so none of them ever ran the
# constructor. It crashed on the first real use after fragments were wired in: the fragment
# helpers want a Path, the dialog passed a str, and because that line ran outside the try/except
# that guards the widgets the person got an EMPTY window and no message. These build the real thing.

import shutil
import subprocess
import types

_GIT = shutil.which("git")


def _repo_with_fragment(tmp_path):
    def git(*args):
        subprocess.run([_GIT, "-C", str(tmp_path), *args], check=True, capture_output=True,
                       env={**__import__("os").environ, "GIT_CONFIG_GLOBAL": "NUL" if __import__("os").name == "nt" else "/dev/null"})
    git("init", "-q")
    git("config", "user.name", "t")
    git("config", "user.email", "t@example.invalid")
    (tmp_path / "CHANGELOG.md").write_text("# C\n\n## [Unreleased]\n", encoding="utf-8")
    (tmp_path / "changelog.d").mkdir()
    (tmp_path / "changelog.d" / "202601010000-thing-ab12.md").write_text(
        "### Added\n- (x) **A thing.** Why it matters.\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    return str(tmp_path)


@pytest.mark.skipif(_GIT is None, reason="needs git")
def test_the_real_dialog_opens_on_a_repository_with_a_changelog_fragment(tk_root, tmp_path, mocker):
    mocker.patch.object(rw, "messagebox")
    path = _repo_with_fragment(tmp_path)
    dialog = ReleaseWizardDialog(tk_root, path, types.SimpleNamespace(git_exe=_GIT))
    try:
        assert dialog.winfo_exists()
        assert hasattr(dialog, "_body")
        assert len(dialog._frag.folded) == 1 and not dialog._frag.errors
        assert "A thing." in dialog._notes_txt.get("1.0", "end")
        rw.messagebox.showerror.assert_not_called()
    finally:
        dialog.destroy()


@pytest.mark.skipif(_GIT is None, reason="needs git")
def test_a_dialog_that_cannot_read_the_repository_says_so_and_closes_instead_of_staying_blank(tk_root, tmp_path, mocker):
    box = mocker.patch.object(rw, "messagebox")
    mocker.patch.object(rw.cf, "collect", side_effect=RuntimeError("boom"))
    path = _repo_with_fragment(tmp_path)
    created = []
    original = rw.ReleaseWizardDialog.__init__

    def spy(self, *a, **k):
        created.append(self)
        original(self, *a, **k)
    mocker.patch.object(rw.ReleaseWizardDialog, "__init__", spy)
    rw.ReleaseWizardDialog(tk_root, path, types.SimpleNamespace(git_exe=_GIT))
    assert "could not open" in box.showerror.call_args[0][0] and "boom" in box.showerror.call_args[0][1]
    assert not created[0].winfo_exists(), "the half-built window was left on screen"


@pytest.mark.skipif(_GIT is None, reason="needs git")
def test_the_dialog_keeps_its_artefact_listing_and_its_title_hint(tk_root, tmp_path, mocker):
    mocker.patch.object(rw, "messagebox")
    path = _repo_with_fragment(tmp_path)
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "tokensave-manager.exe").write_bytes(b"MZ" * 10)
    dialog = ReleaseWizardDialog(tk_root, path, types.SimpleNamespace(git_exe=_GIT))
    try:
        assert "tokensave-manager.exe" in dialog._artefact_lbl.cget("text")
        assert not dialog._title_var.get().startswith("Release ")
    finally:
        dialog.destroy()
