# Qt (PySide6) widgets: behaviour that does not raise

Read before building or testing a Qt view. Each was measured on OpenChem Studio.

## 1. A new table already has a sort: column 0, descending

**Symptom.** The first `setSortingEnabled(True)` after filling a table reorders
it, before anyone has clicked a header.

**Cause.** A fresh `QHeaderView` has its sort indicator on column 0, descending,
and enabling sorting re-applies it. It is invisible when the data happens to be in
that order, so only a test of the actual row order catches it.

**Fix.** `header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)` before
`setSortingEnabled(True)`, on every repopulation that should drop a user's sort.

## 2. Enter presses a button nobody chose

**Cause.** A dialog with no default button makes the first auto-default push
button in its focus chain the default, and a key the focused control passes on
presses it if it is visible. Measured: Enter in a section list pressed "Forget"
and discarded a remembered folder. A test of Enter in a different control passed
with the defect present, because the button was hidden on that page.

**Fix.** `setAutoDefault(False)` on destructive buttons, or name the default.
Press Enter from each focusable control, on the page where the button is visible.

## 3. A wrapped label that can grow and never shrink

**Cause.** `QLabel.heightForWidth` never answers below the label's own minimum
height. A widget that states its height with `setFixedHeight` measures at least
that next time. A first measurement at Qt's default width of 100 px stuck: a row
held 272 px for text needing 96.

**Fix.** Release the minimum (`setMinimumHeight(0)`) before measuring again, and
do not rely on `width <= 0` to detect "not laid out yet": it is 100.

## 4. A timer outlives its window

**Fix.** `QTimer.singleShot(ms, window, obj.method)`: with the window as context
Qt cancels it when the window dies. A lambda holding the object has neither
protection.

## 5. In tests, state leaks between files

- `deleteLater()` only posts an event, and `processEvents()` does not deliver it.
  A pytest run never returns from an event loop, so deletes pile up and crash a
  later test. Flush each widget's own DeferredDelete when the test is done.
- A synthetic `Ctrl+Shift` click that opens a window can leave the modifier held
  for the rest of the run (a later `selectRow` then toggles). Fail the test that
  leaves one down, in an autouse fixture, so the leaker is named and not its victim.

## When you add to this file

The bar: >15 minutes, it failed *silently* or misleadingly, and it is about Qt
itself rather than one application.
