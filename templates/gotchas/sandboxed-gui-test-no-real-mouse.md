# A sandboxed GUI test must not use the real mouse

Read this before you drive an application inside Windows Sandbox (or any
remote-desktop-style guest), or before you add real pointer input to a GUI test
on a machine a person is working on. All of it was measured in OpenChem Studio's
sandbox driver; the matrix is `tests/fixtures/sandbox_input_matrix.json` in a
project that scaffolded `templates/sandbox/`. Windows 11 24H2 at the time.

**Symptom:** you start a sandboxed test and the person's own cursor jumps around
the host screen for the whole run. Or a hover test passes although nothing was
ever hovered. Or a nested menu closes instead of opening.

---

## 1. The sandbox copies every guest MOUSE move onto the host cursor

The sandbox's remote-desktop window is a normal host window. A mouse move made by
the guest (`SetCursorPos`, `mouse_event`, `SendInput`) is forwarded to the host's
real cursor. So the guest's real mouse is out for as long as a person works on the
host, exactly like driving the host's own queue.

Not fixable by hiding it: a private window station for the agent was tried and
refused, and the agent cannot start without that window. Measured leak: a host
poller at 10 ms over 100 s sees every move in `mouse` mode and none in `post`.

**Fix:** default to **window messages posted to the window under the point**
(`post` mode). Delivers move, hover, double/right/middle click, Ctrl/Shift-click,
wheel, horizontal wheel and drags, including into a Chromium view inside a Qt app.
It cannot do OLE drag-and-drop or tooltips (both read the hardware cursor). Use
**touch injection** (`InjectTouchInput`) for a drag-and-drop between widgets: no
cursor leak, but no hover, wheel or middle click, and a right click is a 1.3 s
long press that must repeat its position (else error 1460). Keep `mouse` as an
explicit, opt-in mode for a run nobody is watching.

## 2. A mode that cannot do a step must throw

A silent no-op is how a hover test passes without hovering. Each action asks for
what it needs (hover, wheel, middle, OLE) and a mode without it raises
`'wheel' is not possible in input mode 'touch'`. Judge the measured matrix in
pure code so that a mode that changes with a Windows update is reported, and a
documented limit that lifts is news, not a pass.

## 3. In `post` mode the system keeps saying the mouse left

The real cursor is elsewhere, so the window keeps receiving "mouse left". Hover
effects and nested submenus need the move **repeated** while resting. One lone
move before a click closed nested Qt submenus (9 of 17 entries lost); a 240 ms
dwell of repeated moves fixed it.

## 4. A modifier must be held when the message is PROCESSED

Not only when it is posted. Ctrl+wheel posted with Ctrl already released is a
plain wheel. Wait (150 ms was enough) between posting and releasing.

## 5. Smaller traps on the way

- `Start-Job -InitializationScript` with pasted text blows the 32,768-character
  command line: dot-source a file instead. The job is MTA, so `Set-Clipboard`
  throws: use `clip.exe`. `Start-Sleep 400` is 400 **seconds**.
- Edited kit files do not reach a running sandbox (the share is a copy), and
  `agent.ps1` changes need a restart. Only one sandbox can run per machine:
  never start one without knowing nobody else's is running, and stop only yours.
- Build from a clean, fixed commit in a **separate** worktree, record the SHA and
  the exe hash, and map that copy read-only. Mapping the live `dist` tests
  whatever was last built.
- A PASS needs an observed postcondition; stale or altered answers are refused;
  a harness kill is never a crash. A guest that answers "ok" to everything passes.
- On Qt, UI Automation's AutomationId is an objectName path, geometry comes from
  the UIA rectangle, and an owned dialog is a descendant of the main window.
  QSettings is the guest registry: a data-root variable moves only data and logs.

## Related

`verifying-a-gui.md` is the in-process alternative (no input at all, state-aware,
cannot see pixels). The two do not talk to each other yet; see
the sandbox kit's own README (`tools/sandbox_driver/README.md`).
