"""The two-click release window, built for real."""

from __future__ import annotations

import types

from dialogs import release_run_dialog as mod
from helpers import release_run as rr


def _dialog(tk_root, mocker, record=None):
    mocker.patch.object(mod.rr, "load_record", return_value=record)
    mocker.patch.object(mod.rr, "last_release", return_value="1.0.0")
    return mod.ReleaseRunDialog(tk_root, "D:/p", types.SimpleNamespace(raw={}, git_exe="git"),
                                drafter=lambda _c, _v, _e: ("the summary", "note"))


def test_prepare_then_make_release_runs_only_after_yes(tk_root, wait_for, mocker):
    record = rr.Record(version="1.1.0", workdir="w", base="master")
    mocker.patch.object(mod.rr, "prepare", return_value=rr.Prepared(record, "e", ["pyproject.toml"], []))
    ask = mocker.patch.object(mod.messagebox, "askyesno", return_value=False)
    approve = mocker.patch.object(mod.rr, "approve")
    d = _dialog(tk_root, mocker)
    try:
        wait_for(lambda: d._version.get() == "1.1.0")
        assert str(d._go_btn["state"]) == "disabled"
        d._prepare()
        wait_for(lambda: str(d._go_btn["state"]) == "normal")
        assert d._summary.get("1.0", "end").strip() == "the summary"
        d._approve()
        assert "pushes the tag v1.1.0" in ask.call_args[0][1]
        approve.assert_not_called()
    finally:
        d.destroy()


def test_an_unfinished_release_offers_continue_and_shows_where_it_failed(tk_root, wait_for, mocker):
    record = rr.Record(version="1.1.0", workdir="w", base="master", summary="s", approved=True)

    class Failing:
        def __init__(self, env, path, rec, report, stop=None):
            self.report = report

        def run(self):
            self.report("checks", "fail", "checks failed: t")
            raise rr.ReleaseError("checks failed: t")

    mocker.patch.object(mod.rr, "Shipper", Failing)
    mocker.patch.object(mod.rr, "approve")
    d = _dialog(tk_root, mocker, record)
    try:
        wait_for(lambda: d._go_btn["text"] == "Continue v1.1.0")
        d._approve()
        wait_for(lambda: "checks failed" in d._rows["checks"][1]["text"] and str(d._go_btn["state"]) == "normal")
        assert d._rows["checks"][0]["text"] == "✖"
    finally:
        d.destroy()
