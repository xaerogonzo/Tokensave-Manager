# The Windows Sandbox GUI driver (template)

Not copied into projects (the scaffold copies the files listed in `src/helpers/sandbox_template.py`).
This page is for whoever maintains the template.

## What it is, and where it came from

A kit built and measured in OpenChem Studio (PR #719 there, then made reusable, source commit `e4d1c19a` on its branch
`claude/sandbox-driver-max`). It drives a project's **frozen build** inside Windows Sandbox with real pointer and
keyboard input while the person at the host keeps their mouse. Host PowerShell writes numbered, hashed scripts into
a read-only share; a guest agent runs them; pure Python on the host judges the answers and fails closed.

Treat it as **measured findings plus a working reference**, not as a framework to preserve byte for byte. The findings
are in `templates/gotchas/sandboxed-gui-test-no-real-mouse.md` and the fidelity matrix in
`tests/fixtures/sandbox_input_matrix.json`. If Manager later builds its own driver, keep the facts and the judge.

## Layout

| Here | Lands in a scaffolded project |
|---|---|
| `tools/sandbox_driver/**`, `tests/**` | the same paths (the kit's tests find it by them) |
| `examples/openchem/**` | `tools/sandbox_driver/examples/openchem/**`, only when asked for |
| (generated, not stored) | `tools/sandbox_driver/sandbox-project.json`, guessed from the folder name |

`export_kit.py` is deliberately not carried: it is how the source project re-exports itself. The kit README has a
note saying so. A refresh from the source project is a deliberate act: re-export there, diff, copy in, run
`tests/test_sandbox_template.py`. The scaffold never refreshes a project that already has the kit.

## Relation to `templates/drive/` (the in-process driver)

They **complement** each other and do **not** talk to each other:

| | `templates/drive/` | `templates/sandbox/` |
|---|---|---|
| Runs | inside the app's process, on the toolkit timer | outside: a guest agent in Windows Sandbox |
| Sees | state: model, widgets, jobs; an error ledger | UI Automation, pixels, process state, the log |
| Sends | no real input | real input (window messages, touch), no host cursor |
| Needs | nothing | Windows 11 24H2 with Windows Sandbox on, a frozen build |
| Best for | fast checks, every commit | does the shipped exe work on a clean machine |

The sandbox starts the app with the drive variables cleared (`clear_env` in `sandbox-project.json`) for a clean
baseline. **Combining them is an unproven proposal, not a feature.** The idea: the guest starts the app with a
drive script that only asserts (`expect`, `expect_clean`, `*_report` dumps) while real input acts, and the verdict is
the ledger plus screenshots. Open problems, none prototyped: sequencing (a drive step that waits on a file the guest
writes, or the guest polling the report), and the drive script must not change the behaviour under test. A prototype
needs a running sandbox, which is one-per-machine; do not claim it works before that run.

## Tests

`tests/test_sandbox_template.py` scaffolds into a scratch project (with and without examples, Tk and Qt config),
checks bytes, never-overwrite and the generated config, and runs the kit's own `tests/test_sandbox_kit.py` there.
It starts no sandbox.
