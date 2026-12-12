### Changed
- (installer) **Running Setup over an installation now asks whether to repair or uninstall.** It also always shows the folder page, and Browse can make a new folder; a picked folder that holds other things gets a `TokenSave Manager` subfolder, because upgrades delete `templates\` and `docs\` under the install folder.
- (installer) **The Start menu has a TokenSave Manager folder with an Uninstall entry.** It replaces the single shortcut, which an upgrade removes; people look for the uninstaller there.
