# Windows Sandbox GUI driver (reusable kit)

> **Scaffolded by TokenSave Manager.** `sandbox-project.json` beside `sandbox.ps1` was written from this project's
> folder name: check every value (exe, data-root variable, log name, crash pattern) against the real application before
> the first `start`. The scaffold does not carry `export_kit.py` (that is how the project the kit came from re-exports it);
> ignore the lines below that mention it. `examples/` is present only if it was asked for.

Drives a project's **frozen build** inside Windows Sandbox with real pointer and keyboard input, while the person at
the host keeps their own mouse. A guest agent runs numbered, checked PowerShell scripts; the host reads the answers
and judges them with pure Python. The kit knows nothing about the application: one file, `sandbox-project.json`,
says which exe to start and where its log is.

The project that built the kit keeps its own walkthrough (what was measured, what it found) in `docs/SANDBOX_GUI_TESTING.md`;
its crawl, flows and judge are the worked example under `examples/<slug>/` after an export.

## What is the kit and what is the project

| Kit (copy as is) | Project (write per application) |
|---|---|
| `sandbox.ps1`, `agent.ps1`, `input.ps1` | `sandbox-project.json` (name, exe, data-root variable, log name, crash pattern) |
| `guest/Start-App.ps1`, `Check-App.ps1`, `Probe-Ui.ps1` | `guest/Crawl-*.ps1`, `Flows.ps1`: what to click, with which fixed data |
| `guest/Probe-Input.ps1`, `InputProbeWindow.ps1` | `host/menu_inventory.py`, `sbx_judge.py`, `build_report.py`: what the application offers and what counts as a pass |
| `host/sbx_protocol.py`, `sbx_health.py`, `sbx_report.py`, `sbx_input.py` | |
| `tests/test_sandbox_kit.py`, `tests/fixtures/sandbox_input_matrix.json` | |

`export_kit.py DEST` writes the kit (and the source project's own pieces as `examples/<slug>/`) to another project, in the same relative
layout, so the kit's own tests run there unchanged. The kit's tests fail if a kit file names a project.

## Starting

```powershell
powershell -File tools\sandbox_driver\sandbox.ps1 preflight      # is Windows Sandbox usable? BLOCKED is not an app failure
powershell -File tools\sandbox_driver\sandbox.ps1 start          # builds a run folder, starts the sandbox and the agent
powershell -File tools\sandbox_driver\sandbox.ps1 run 'Shot first'
powershell -File tools\sandbox_driver\sandbox.ps1 stop
```

Only one sandbox can run at a time on a machine. The build is mapped read-only at `C:\app`; the guest writes to
`C:\out` (results, screenshots, the app's data folder and log), which the host reads live. Editing a kit file in the
repository does not reach a running sandbox: copy it into the run's `share` folder, or restart. `agent.ps1`
changes need a restart.

## Input: pick the mode that can do the step

The sandbox's remote-desktop window copies every guest **mouse** move onto the host's cursor, so the real mouse
cannot be used while a person is working. Three modes, chosen by a file in the guest's `C:\out` or per step:

| | `post` (default) | `touch` | `mouse` |
|---|---|---|---|
| select | default | `C:\out\input-mode-touch` | `C:\out\input-mode-mouse` |
| leaks to host cursor | no | no | **yes, every move** |
| click, double click, drag | yes | yes | yes |
| right, middle click | yes | right = 1.3 s long press; no middle | yes |
| hover (effects) | yes (`Hover` repeats the move) | no | yes |
| wheel, horizontal wheel | yes | no | yes |
| modifier + pointer | yes | yes | yes |
| Chromium view inside the app | yes | yes | yes |
| OLE drag and drop | **no** | yes | yes |
| tooltips (Qt and Chromium) | **no** | no | yes |

```powershell
Hover 340 144 1500                              # pointer rests there (post/mouse); refuses in touch
Click 500 300 -Mods 'ControlKey'                # ctrl+click
Wheel 450 400 -120 -Mods 'ControlKey'           # ctrl+wheel down one notch
With-InputMode 'touch' { Drag 260 90 900 500 }  # a drag-and-drop between widgets
Get-InputCaps                                    # what this mode can do
```

A step asks for what it needs; a mode that cannot do it **throws** (`'wheel' is not possible in input mode 'touch'`)
instead of doing nothing, because a hover test that silently skips the hover passes.

`Test-InputFidelity -Mode post|touch` (`guest/Probe-Input.ps1`) opens a plain window that logs every event and
tries every action; `host/sbx_input.py` judges what arrived. The measured result is
`tests/fixtures/sandbox_input_matrix.json`. Run it again whenever Windows or the sandbox updates.

### Measured traps (post mode)
- The system believes the cursor is elsewhere, so it keeps sending the window "mouse left". A hover effect or a
  nested submenu needs the move repeated (`Hover`, `Rest-Pointer`, and the dwell inside `Post-Click`); a click after
  one lone move closed a nested menu instead of opening it.
- A modifier must be held while the message is **processed**, not only while it is posted (`Wheel` waits 150 ms).
- A Qt tooltip that was already showing when the app started (the guest cursor was resting on a widget) never goes
  away and never updates. A click on an inert spot, such as the title bar, clears it.
- `Start-Sleep 400` is 400 **seconds**. Use `-Milliseconds`.
- The agent's job is not STA: `Set-Clipboard` throws; use `Set-GuestClipboard` (`clip.exe`).
- Touch injection fails with error 1460 if a contact is held without updates: a long press repeats its position.

## Adapting to another application
1. `export_kit.py <project root>`, then edit `tools/sandbox_driver/sandbox-project.json`.
2. Freeze a build from a clean commit in a **separate** worktree and record its SHA and exe hash; map that copy,
   never the live `dist`.
3. `sandbox.ps1 start`, then `Start-App`, `Check-App`, `Probe-Ui.ps1` (does UI Automation describe the
   controls?), then `Test-InputFidelity`.
4. Write the crawl or flow for the application with `Find-Ui` (UI Automation finds, it never invokes),
   `Click`/`Hover`/`Wheel`/`Drag`, and report facts; let `sbx_judge`-style pure code decide, and make a PASS need an
   observed postcondition.
5. Point `sbx_health.py`'s record pattern at the application's own log format; the fixture test says what it no
   longer reads.
