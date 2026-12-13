### Changed
- (tools) **Tool Manager can still Install and Remove a ruff beside conda's.** A PATH-ready conda Scripts\\ruff.exe no longer greys out Install. Install adds a uv copy under ~/.local/bin; Update and Remove act only on that copy. Conda's binary is left alone. The same split applies to pyright/markdownlint versus a copy this Manager did not write.
