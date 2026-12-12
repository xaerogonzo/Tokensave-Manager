### Fixed
- (templates) **The drive starter and the frozen smoke starter now fit each other.** The driver ignored the report path the launcher set and wrote none of the fields the judge requires, so a project that adopted both failed every smoke run. It also raised while exiting in a windowed build, which could turn a failed run into exit 0.

### Changed
- (templates) **The drive starter gains a `shot` step, a private data folder and an isolated runner.** `run_isolated.py` and `window_capture.py` are now scaffolded beside the driver.
- (templates) **The installer starter takes OpenChem Studio's later fixes.** A repair-or-uninstall prompt on re-run, the folder page always shown, Make New Folder in Browse, and a Start menu uninstall entry.
