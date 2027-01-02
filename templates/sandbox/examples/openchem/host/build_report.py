"""Build REPORT.md for one sandbox run from what the guest wrote.

    python tools/sandbox_driver/host/build_report.py D:\\_scratch\\OpenChem-sandbox\\runs\\<run-id> [--identity build-identity.json]

Reads `<run>/out/events.jsonl` (facts the guest observed), judges each crawl event with `sbx_judge`, attaches the
application's own log records to the event whose time window they fall in (`sbx_health.LogCursor`, rotation-aware),
and writes `<run>/reports/REPORT.md`. Screenshots are referenced by their path in `<run>/out`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


def _sibling(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


health, judge, report = _sibling("sbx_health"), _sibling("sbx_judge"), _sibling("sbx_report")


def attach_logs(events: list[dict], records: list) -> None:
    """Give each event the log records stamped from ITS start up to the next event's start.

    The guest stamps an event's `time` when the step BEGINS, so a record belongs to the last event that had
    begun. Records before the first event (start-up) go to the first, so none is dropped. Second resolution:
    a record on the boundary second goes to the later step, and the report says 'during this step', never 'caused by'.
    """
    starts = [e.get("time", "") for e in events]
    for event in events:
        event["log_records"] = []
    for r in records:
        owner = 0
        for i, t in enumerate(starts):
            if t and t <= r.timestamp:
                owner = i
        if r.level in ("WARNING", "ERROR", "CRITICAL"):
            events[owner]["log_records"].append({"class": health.classify_record(r), "raw": r.raw})


def judged_events(events: list[dict], out_dir: Path) -> list[dict]:
    for event in events:
        if "nav" in event and "status" not in event:
            event.update(judge.judge(event))
            event.setdefault("expected", "the entry is reachable by real clicks and does what its name says without an error")
        shot = event.get("screenshot")
        if shot:
            event["screenshot"] = str(out_dir / Path(shot).name)
    return events


def main(argv: list[str]) -> int:
    run = Path(argv[1])
    identity_path = Path(argv[argv.index("--identity") + 1]) if "--identity" in argv else run.parent.parent / "build-identity.json"
    out = run / "out"
    events = report.read_events(out / "events.jsonl")
    records = health.LogCursor(out / "data" / "logs").poll() if (out / "data" / "logs").exists() else []
    events = judged_events(events, out)
    attach_logs(events, records)
    identity = json.loads(identity_path.read_text(encoding="utf-8")) if identity_path.exists() else {}
    identity.setdefault("run", run.name)
    ready = out / "ready"
    if ready.exists():
        identity.setdefault("screen", ready.read_text(encoding="utf-8").strip())
    identity.setdefault("sandbox_config", "VGpu on, no network, clipboard/audio/video/printer off, 8 GB; app read-only, no ORCA/Vina/xtb")
    identity.setdefault("gpu_flags", "default (QTWEBENGINE_CHROMIUM_FLAGS unset)")
    (run / "reports").mkdir(exist_ok=True)
    target = run / "reports" / "REPORT.md"
    target.write_text(report.render(events, identity), encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
